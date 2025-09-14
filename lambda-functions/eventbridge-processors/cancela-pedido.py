import json
import os
import boto3
from datetime import datetime
from botocore.exceptions import ClientError

# Variáveis de ambiente
DYNAMODB_TABLE_NAME = os.environ['DYNAMODB_TABLE_NAME']

# Clientes AWS
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(DYNAMODB_TABLE_NAME)

def lambda_handler(event, context):
    print(f"Evento SQS (cancelamento) recebido: {json.dumps(event, default=str)}")
    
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
                print(f"ERRO: Campo 'detail' não encontrado no evento: {eventbridge_event}")
                failed_count += 1
                continue

            # Verificar se é o tipo de evento correto
            detail_type = eventbridge_event.get('detail-type', '')
            if detail_type != 'CancelarPedido':
                print(f"Evento ignorado - tipo incorreto: {detail_type}")
                continue

            source = eventbridge_event.get('source', '')
            if source != 'lab.aula4.operacoes':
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

            print(f"Processando cancelamento para pedido: {pedido_id}")

            # Verificar se o pedido existe antes de cancelar
            try:
                existing_response = table.get_item(Key={'pedidoId': str(pedido_id)})
                
                if 'Item' not in existing_response:
                    print(f"AVISO: Pedido {pedido_id} não encontrado no DynamoDB. Não será cancelado.")
                    # Não consideramos como falha, apenas log
                    processed_count += 1
                    continue
                
                existing_item = existing_response['Item']
                current_status = existing_item.get('statusPedido', '')
                
                # Verificar se o pedido já está cancelado
                if current_status == 'CANCELADO':
                    print(f"AVISO: Pedido {pedido_id} já está cancelado. Ignorando.")
                    processed_count += 1
                    continue
                
                print(f"Status atual do pedido {pedido_id}: {current_status}")
                    
            except Exception as get_error:
                print(f"Erro ao verificar existência do pedido {pedido_id}: {str(get_error)}")
                failed_count += 1
                raise get_error

            # Preparar timestamp
            current_timestamp = datetime.utcnow().isoformat() + "Z"
            
            try:
                # Atualizar status no DynamoDB
                update_expression = "SET #status = :status, timestampAtualizacao = :ts, timestampCancelamento = :ts_cancel"
                expression_attribute_names = {
                    '#status': 'statusPedido'
                }
                expression_attribute_values = {
                    ':status': 'CANCELADO',
                    ':ts': current_timestamp,
                    ':ts_cancel': current_timestamp
                }
                
                # Adicionar informações de cancelamento
                try:
                    update_expression += ", motivoCancelamento = :motivo, statusAnterior = :status_anterior"
                    expression_attribute_values[':motivo'] = 'Cancelamento via API'
                    expression_attribute_values[':status_anterior'] = current_status
                    
                    # Adicionar histórico de cancelamento se não existir
                    update_expression += ", historicoCancelamento = if_not_exists(historicoCancelamento, :cancel_info)"
                    expression_attribute_values[':cancel_info'] = {
                        'timestamp': current_timestamp,
                        'statusAnterior': current_status,
                        'origem': 'API_OPERACOES',
                        'motivoDetalhado': f'Pedido cancelado via operações API em {current_timestamp}'
                    }
                    
                except Exception as cancel_info_error:
                    print(f"Aviso: Não foi possível adicionar informações detalhadas de cancelamento: {str(cancel_info_error)}")
                    # Mantém apenas o essencial se der erro
                    update_expression = "SET #status = :status, timestampAtualizacao = :ts"
                    expression_attribute_values = {
                        ':status': 'CANCELADO',
                        ':ts': current_timestamp
                    }
                
                response = table.update_item(
                    Key={'pedidoId': str(pedido_id)},
                    UpdateExpression=update_expression,
                    ExpressionAttributeNames=expression_attribute_names,
                    ExpressionAttributeValues=expression_attribute_values,
                    ReturnValues="UPDATED_NEW"
                )
                
                print(f"Pedido {pedido_id} cancelado com sucesso")
                print(f"Status anterior: {current_status} -> Status atual: CANCELADO")
                print(f"Resposta DynamoDB: {json.dumps(response.get('Attributes', {}), default=str)}")
                
            except ClientError as db_error:
                error_code = db_error.response.get('Error', {}).get('Code', 'Unknown')
                print(f"Erro do DynamoDB ao cancelar pedido {pedido_id}: {error_code} - {str(db_error)}")
                failed_count += 1
                raise db_error
                
            except Exception as update_error:
                print(f"Erro geral ao cancelar pedido {pedido_id}: {str(update_error)}")
                failed_count += 1
                raise update_error

            processed_count += 1
            print(f"Cancelamento do pedido {pedido_id} processado com sucesso")

        except json.JSONDecodeError as je:
            print(f"Erro de JSON ao processar registro {record.get('messageId', 'unknown')}: {str(je)}")
            print(f"Body problemático: {record.get('body', 'N/A')[:500]}...")
            failed_count += 1
            raise je
            
        except Exception as e:
            error_msg = f"Erro geral ao processar cancelamento do registro {record.get('messageId', 'unknown')}"
            if pedido_id:
                error_msg += f" (pedidoId: {pedido_id})"
            error_msg += f": {str(e)}"
            
            print(error_msg)
            failed_count += 1
            # Levantar exceção para que SQS possa reprocessar ou enviar para DLQ
            raise e
    
    # Log do resultado final
    total_records = len(event['Records'])
    print(f"Processamento de cancelamentos concluído: {processed_count}/{total_records} sucessos, {failed_count} falhas")
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Processamento de cancelamentos concluído',
            'processed': processed_count,
            'failed': failed_count,
            'total': total_records
        }, ensure_ascii=False)
    }