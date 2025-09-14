import json
import os
import boto3
from datetime import datetime
import urllib.parse
import uuid
from botocore.exceptions import ClientError

# Variáveis de ambiente
DYNAMODB_TABLE_NAME = os.environ['DYNAMODB_TABLE_NAME']
SNS_TOPIC_ARN = os.environ['SNS_TOPIC_ARN']
SQS_FIFO_PEDIDOS_URL = os.environ['SQS_FIFO_PEDIDOS_URL']

# Clientes AWS
s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
sns = boto3.client('sns')
sqs = boto3.client('sqs')
table = dynamodb.Table(DYNAMODB_TABLE_NAME)

def lambda_handler(event, context):
    print(f"Evento SQS (arquivos) recebido: {json.dumps(event, default=str)}")
    
    processed_files = 0
    failed_files = 0
    total_pedidos_enviados = 0
    
    for record in event['Records']:
        s3_event_message_body = record['body']
        object_key = None
        bucket_name = None
        
        try:
            # Parse da mensagem SQS que contém o evento do S3
            s3_event_message = json.loads(s3_event_message_body)
            
            # Verificar se é uma mensagem SNS (S3 -> SNS -> SQS)
            if 'Message' in s3_event_message and isinstance(s3_event_message['Message'], str):
                s3_notification = json.loads(s3_event_message['Message'])
            else:
                # Mensagem direta do S3 (S3 -> SQS)
                s3_notification = s3_event_message

            print(f"Processando notificação S3: {json.dumps(s3_notification, default=str)}")

            # Processar cada record do S3
            s3_records = s3_notification.get('Records', [])
            if not s3_records:
                print("AVISO: Nenhum record S3 encontrado na notificação")
                continue
                
            for s3_record in s3_records:
                if 's3' not in s3_record:
                    print(f"Record S3 inválido (sem campo 's3'): {s3_record}")
                    continue
                
                # Extrair informações do arquivo
                try:
                    bucket_name = s3_record['s3']['bucket']['name']
                    object_key_encoded = s3_record['s3']['object']['key']
                    object_key = urllib.parse.unquote_plus(object_key_encoded)
                    
                    # Informações adicionais do evento S3
                    event_name = s3_record.get('eventName', 'Unknown')
                    file_size = s3_record['s3']['object'].get('size', 0)
                    
                    print(f"Processando arquivo: s3://{bucket_name}/{object_key}")
                    print(f"Evento: {event_name}, Tamanho: {file_size} bytes")
                    
                except KeyError as key_error:
                    print(f"Erro ao extrair informações do record S3: {str(key_error)}")
                    print(f"Record problemático: {json.dumps(s3_record, default=str)}")
                    failed_files += 1
                    continue

                # Verificar se é um arquivo JSON
                if not object_key.lower().endswith('.json'):
                    print(f"Arquivo {object_key} não é JSON. Ignorando.")
                    continue

                # Verificar tamanho do arquivo (limite de 10MB para Lambda)
                if file_size > 10 * 1024 * 1024:  # 10MB
                    error_msg = f"Arquivo {object_key} muito grande ({file_size} bytes). Limite: 10MB"
                    print(error_msg)
                    await_register_file_error(object_key, bucket_name, "ARQUIVO_MUITO_GRANDE", error_msg)
                    await_send_sns_notification(error_msg, f"Arquivo Muito Grande - {object_key}")
                    failed_files += 1
                    continue

                try:
                    # Ler arquivo do S3
                    print(f"Lendo arquivo do S3: {object_key}")
                    s3_object = s3.get_object(Bucket=bucket_name, Key=object_key)
                    file_content = s3_object['Body'].read().decode('utf-8')
                    
                    print(f"Arquivo lido com sucesso. Tamanho do conteúdo: {len(file_content)} caracteres")
                    
                    # Inicializar variáveis de validação
                    status_validacao_arquivo = "ERRO_VALIDACAO_ARQUIVO"
                    detalhes_erro_arquivo = "Conteúdo do arquivo não é JSON válido."
                    arquivo_data = None
                    pedidos_no_arquivo = 0

                    try:
                        # Parse do JSON
                        arquivo_data = json.loads(file_content)
                        print("JSON parseado com sucesso")
                        
                        # Validação básica do schema do arquivo
                        if not isinstance(arquivo_data, dict):
                            detalhes_erro_arquivo = "Arquivo deve conter um objeto JSON na raiz"
                            raise ValueError(detalhes_erro_arquivo)
                            
                        if 'lista_pedidos' not in arquivo_data:
                            detalhes_erro_arquivo = "Campo 'lista_pedidos' não encontrado no arquivo"
                            raise ValueError(detalhes_erro_arquivo)
                            
                        if not isinstance(arquivo_data['lista_pedidos'], list):
                            detalhes_erro_arquivo = "Campo 'lista_pedidos' deve ser uma lista"
                            raise ValueError(detalhes_erro_arquivo)
                            
                        lista_pedidos = arquivo_data['lista_pedidos']
                        pedidos_no_arquivo = len(lista_pedidos)
                        
                        if pedidos_no_arquivo == 0:
                            detalhes_erro_arquivo = "Lista de pedidos está vazia"
                            raise ValueError(detalhes_erro_arquivo)
                            
                        if pedidos_no_arquivo > 100:  # Limite por arquivo
                            detalhes_erro_arquivo = f"Muitos pedidos no arquivo ({pedidos_no_arquivo}). Limite: 100"
                            raise ValueError(detalhes_erro_arquivo)

                        print(f"Schema do arquivo {object_key} validado. {pedidos_no_arquivo} pedidos encontrados.")
                        status_validacao_arquivo = "ARQUIVO_VALIDADO"
                        detalhes_erro_arquivo = None

                        # Processar pedidos do arquivo
                        pedidos_processados = 0
                        pedidos_com_erro = 0
                        
                        for i, pedido_item in enumerate(lista_pedidos):
                            try:
                                if not isinstance(pedido_item, dict):
                                    print(f"Item {i+1} não é um dicionário: {pedido_item}")
                                    pedidos_com_erro += 1
                                    continue
                                    
                                # Validar campos obrigatórios
                                if 'id_pedido_arquivo' not in pedido_item or not pedido_item['id_pedido_arquivo']:
                                    print(f"Item {i+1}: Campo 'id_pedido_arquivo' ausente ou vazio")
                                    pedidos_com_erro += 1
                                    continue
                                    
                                if 'id_cliente_arquivo' not in pedido_item or not pedido_item['id_cliente_arquivo']:
                                    print(f"Item {i+1}: Campo 'id_cliente_arquivo' ausente ou vazio")
                                    pedidos_com_erro += 1
                                    continue

                                # Validar itens do pedido
                                itens_pedido = pedido_item.get('itens_pedido_arquivo', [])
                                if not isinstance(itens_pedido, list) or len(itens_pedido) == 0:
                                    print(f"Item {i+1}: Campo 'itens_pedido_arquivo' deve ser uma lista não vazia")
                                    pedidos_com_erro += 1
                                    continue

                                # Formatar pedido para o sistema
                                pedido_formatado = {
                                    'pedidoId': str(pedido_item['id_pedido_arquivo']).strip(),
                                    'clienteId': str(pedido_item['id_cliente_arquivo']).strip(),
                                    'itens': itens_pedido,
                                    'origem': 'S3_FILE',
                                    'nomeArquivoOriginal': object_key,
                                    'timestamp_extracao_arquivo': datetime.utcnow().isoformat() + "Z"
                                }
                                
                                # Enviar para fila SQS FIFO com deduplication ID único
                                deduplication_id = f"{object_key}-{pedido_formatado['pedidoId']}-{uuid.uuid4()}"
                                
                                sqs_response = sqs.send_message(
                                    QueueUrl=SQS_FIFO_PEDIDOS_URL,
                                    MessageBody=json.dumps(pedido_formatado, ensure_ascii=False),
                                    MessageGroupId=str(pedido_formatado['pedidoId']),
                                    MessageDeduplicationId=deduplication_id
                                )
                                
                                pedidos_processados += 1
                                total_pedidos_enviados += 1
                                print(f"Pedido {pedido_formatado['pedidoId']} do arquivo {object_key} enviado para SQS FIFO. MessageId: {sqs_response['MessageId']}")
                                
                            except Exception as pedido_error:
                                print(f"Erro ao processar pedido {i+1} do arquivo {object_key}: {str(pedido_error)}")
                                pedidos_com_erro += 1
                        
                        print(f"Processamento do arquivo {object_key} concluído:")
                        print(f"- Total de pedidos: {pedidos_no_arquivo}")
                        print(f"- Processados com sucesso: {pedidos_processados}")
                        print(f"- Com erro: {pedidos_com_erro}")
                        
                        # Se nenhum pedido foi processado, considerar como erro
                        if pedidos_processados == 0:
                            status_validacao_arquivo = "ERRO_PROCESSAMENTO_PEDIDOS"
                            detalhes_erro_arquivo = f"Nenhum pedido válido encontrado. {pedidos_com_erro} pedidos com erro."
                    
                    except json.JSONDecodeError as je:
                        detalhes_erro_arquivo = f"JSON inválido: {str(je)}"
                        print(f"Arquivo {object_key} não é um JSON válido: {detalhes_erro_arquivo}")
                        
                    except ValueError as ve:
                        detalhes_erro_arquivo = str(ve)
                        print(f"Erro de validação no arquivo {object_key}: {detalhes_erro_arquivo}")
                        
                    except Exception as parse_error:
                        detalhes_erro_arquivo = f"Erro no processamento: {str(parse_error)}"
                        print(f"Erro geral no processamento do arquivo {object_key}: {detalhes_erro_arquivo}")

                    # Registrar resultado no DynamoDB
                    await_register_file_validation(object_key, bucket_name, status_validacao_arquivo, 
                                                 detalhes_erro_arquivo, pedidos_no_arquivo, file_size)

                    # Notificar no SNS se houver erro no arquivo
                    if status_validacao_arquivo != "ARQUIVO_VALIDADO":
                        message_sns = f"Erro de validação no ARQUIVO: {object_key} do bucket {bucket_name}.\n"
                        message_sns += f"Status: {status_validacao_arquivo}\n"
                        message_sns += f"Tamanho: {file_size} bytes\n"
                        if detalhes_erro_arquivo:
                            message_sns += f"Detalhes: {detalhes_erro_arquivo}"
                        
                        await_send_sns_notification(message_sns, f"Erro de Validação de ARQUIVO S3 - {object_key}")
                        failed_files += 1
                    else:
                        processed_files += 1

                except ClientError as s3_error:
                    error_code = s3_error.response.get('Error', {}).get('Code', 'Unknown')
                    error_msg = f"Erro S3 ao processar arquivo {object_key}: {error_code} - {str(s3_error)}"
                    print(error_msg)
                    
                    await_register_file_error(object_key, bucket_name, "ERRO_S3", error_msg)
                    await_send_sns_notification(error_msg, f"Erro S3 - {object_key}")
                    failed_files += 1
                    
                except Exception as file_error:
                    error_msg = f"Erro geral ao processar arquivo {object_key}: {str(file_error)}"
                    print(error_msg)
                    
                    await_register_file_error(object_key, bucket_name, "ERRO_PROCESSAMENTO", error_msg)
                    await_send_sns_notification(error_msg, f"Erro de Processamento - {object_key}")
                    failed_files += 1

        except Exception as record_error:
            error_msg = f"Erro crítico ao processar SQS record: {str(record_error)}"
            if object_key:
                error_msg = f"Erro crítico ao processar arquivo {object_key}: {str(record_error)}"
            
            print(error_msg)
            print(f"Record problemático: {s3_event_message_body[:1000]}...")
            
            # Tentar notificar sobre erro crítico
            await_send_sns_notification(error_msg, "Erro Crítico no Processamento de Arquivo S3")
            failed_files += 1
            
            # Levantar exceção para reprocessamento
            raise record_error
    
    # Log final
    total_files = processed_files + failed_files
    print(f"Processamento concluído:")
    print(f"- Arquivos processados: {processed_files}")
    print(f"- Arquivos com falha: {failed_files}")
    print(f"- Total de pedidos enviados: {total_pedidos_enviados}")
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Processamento de arquivos S3 e envio de pedidos concluído',
            'filesProcessed': processed_files,
            'filesFailed': failed_files,
            'totalFiles': total_files,
            'pedidosEnviados': total_pedidos_enviados
        }, ensure_ascii=False)
    }

def await_register_file_validation(filename, bucket, status, error_details, pedido_count, file_size):
    """Registra resultado da validação no DynamoDB"""
    try:
        item_to_put = {
            'nomeArquivo': filename,
            'timestamp': datetime.utcnow().isoformat() + "Z",
            'statusValidacao': status,
            'bucket': bucket,
            'tamanhoArquivo': file_size,
            'quantidadePedidos': pedido_count or 0
        }
        
        if error_details:
            item_to_put['detalhesErro'] = error_details
        
        table.put_item(Item=item_to_put)
        print(f"Status de validação registrado no DynamoDB para {filename}")
        
    except Exception as db_error:
        print(f"Erro ao registrar validação no DynamoDB para {filename}: {str(db_error)}")

def await_register_file_error(filename, bucket, status, error_message):
    """Registra erro de arquivo no DynamoDB"""
    try:
        table.put_item(Item={
            'nomeArquivo': filename,
            'timestamp': datetime.utcnow().isoformat() + "Z",
            'statusValidacao': status,
            'bucket': bucket,
            'detalhesErro': error_message
        })
        print(f"Erro registrado no DynamoDB para {filename}")
    except Exception as db_error:
        print(f"Erro ao registrar erro no DynamoDB para {filename}: {str(db_error)}")

def await_send_sns_notification(message, subject):
    """Envia notificação SNS"""
    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=message,
            Subject=subject
        )
        print(f"Notificação SNS enviada: {subject}")
    except Exception as sns_error:
        print(f"Erro ao enviar notificação SNS: {str(sns_error)}")