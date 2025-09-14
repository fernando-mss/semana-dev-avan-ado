import json
import os
import boto3
from datetime import datetime
from decimal import Decimal

# Variáveis de ambiente
DYNAMODB_TABLE_NAME = os.environ['DYNAMODB_TABLE_NAME']

# Clientes AWS
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(DYNAMODB_TABLE_NAME)

def lambda_handler(event, context):
    print(f"Evento SQS (salvar pedido) recebido: {json.dumps(event, default=str)}")
    
    processed_count = 0
    failed_count = 0
    
    for record in event['Records']:
        pedido_id = None
        try:
            # Parse do evento EventBridge que vem via SQS
            eventbridge_event = json.loads(record['body'])
            print(f"Evento EventBridge recebido via SQS: {json.dumps(eventbridge_event, default=str)}")
            
            # Verificar se é um evento válido do EventBridge
            if 'detail' not in eventbridge_event:
                print(f"AVISO: Campo 'detail' não encontrado no evento: {eventbridge_event}")
                continue

            # Verificar se é o tipo de evento correto
            detail_type = eventbridge_event.get('detail-type', '')
            if detail_type != 'NovoPedidoValidado':
                print(f"Evento ignorado - tipo incorreto: {detail_type}")
                continue

            source = eventbridge_event.get('source', '')
            if source != 'lab.aula1.pedidos.validacao':
                print(f"Evento ignorado - source incorreto: {source}")
                continue

            pedido_data = eventbridge_event['detail']
            
            # Se o detail vier como string, fazer parse novamente
            if isinstance(pedido_data, str):
                pedido_data = json.loads(pedido_data)
            
            pedido_id = pedido_data.get('pedidoId')
            
            if not pedido_id:
                print(f"ERRO: pedidoId não encontrado nos detalhes do evento: {pedido_data}")
                failed_count += 1
                continue

            print(f"Processando salvamento do pedido validado: {pedido_id}")

            # Preparar item para salvar no DynamoDB
            current_timestamp = datetime.utcnow().isoformat() + "Z"
            
            item_to_save = {
                'pedidoId': str(pedido_id),
                'clienteId': str(pedido_data.get('clienteId', '')),
                'itens': pedido_data.get('itens', []),
                'statusPedido': 'PROCESSANDO',
                'origem': pedido_data.get('origem', 'UNKNOWN'),
                'timestamp': pedido_data.get('timestamp', current_timestamp),
                'timestampSalvamento': current_timestamp
            }
            
            # Adicionar campos opcionais se existirem
            optional_fields = [
                'nomeArquivoOriginal', 
                'timestamp_extracao_arquivo',
                'messageId'
            ]
            
            for field in optional_fields:
                if field in pedido_data and pedido_data[field]:
                    item_to_save[field] = pedido_data[field]
            
            print(f"Item a ser salvo: {json.dumps(item_to_save, default=str, ensure_ascii=False)}")

            # Verificar se o pedido já existe
            try:
                existing_response = table.get_item(Key={'pedidoId': str(pedido_id)})
                
                if 'Item' in existing_response:
                    existing_item = existing_response['Item']
                    print(f"Pedido {pedido_id} já existe. Status atual: {existing_item.get('statusPedido', 'N/A')}")
                    
                    # Se já existe e não está cancelado, apenas atualizar timestamp de processamento
                    if existing_item.get('statusPedido') != 'CANCELADO':
                        response = table.update_item(
                            Key={'pedidoId': str(pedido_id)},
                            UpdateExpression="SET timestampProcessamento = :ts, #status = :status",
                            ExpressionAttributeNames={
                                '#status': 'statusPedido'
                            },
                            ExpressionAttributeValues={
                                ':ts': current_timestamp,
                                ':status': 'PROCESSANDO'
                            },
                            ReturnValues="UPDATED_NEW"
                        )
                        print(f"Pedido {pedido_id} atualizado - timestamp de processamento. Resposta: {response}")
                    else:
                        print(f"Pedido {pedido_id} está cancelado, não será reprocessado")
                else:
                    # Pedido não existe, salvar novo
                    response = table.put_item(
                        Item=item_to_save,
                        ConditionExpression='attribute_not_exists(pedidoId)'  # Evitar sobrescrever
                    )
                    print(f"Novo pedido {pedido_id} salvo no DynamoDB")
                    
            except table.exceptions.ConditionalCheckFailedException:
                # Race condition - pedido foi criado entre get_item e put_item
                print(f"Pedido {pedido_id} já foi criado por outro processo")
                
            except Exception as db_error:
                print(f"Erro ao salvar/atualizar pedido {pedido_id} no DynamoDB: {str(db_error)}")
                failed_count += 1
                # Para erros de DynamoDB, levantamos exceção para reprocessamento
                raise db_error

            processed_count += 1
            print(f"Pedido {pedido_id} processado com sucesso")

        except json.JSONDecodeError as je:
            print(f"Erro de JSON ao processar registro {record.get('messageId', 'unknown')}: {str(je)}")
            print(f"Body problemático: {record.get('body', 'N/A')[:500]}...")
            failed_count += 1
            # Para erros de JSON, levantamos exceção
            raise je
            
        except Exception as e:
            error_msg = f"Erro geral ao processar salvamento do registro {record.get('messageId', 'unknown')}"
            if pedido_id:
                error_msg += f" (pedidoId: {pedido_id})"
            error_msg += f": {str(e)}"
            
            print(error_msg)
            failed_count += 1
            # Levantar exceção para que SQS possa reprocessar ou enviar para DLQ
            raise e
    
    # Log do resultado final
    total_records = len(event['Records'])
    print(f"Processamento concluído: {processed_count}/{total_records} sucessos, {failed_count} falhas")
    
    # Se houve falhas, o exception já foi levantado acima
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Processamento de salvamento de pedidos concluído',
            'processed': processed_count,
            'failed': failed_count,
            'total': total_records
        }, ensure_ascii=False)
    }