import json
import os
import boto3
import uuid
from datetime import datetime

# Variáveis de ambiente
SQS_FIFO_PEDIDOS_URL = os.environ['SQS_FIFO_PEDIDOS_URL']

# Clientes AWS
sqs = boto3.client('sqs')

def lambda_handler(event, context):
    print(f"Evento recebido: {json.dumps(event, default=str)}")
    
    # Headers CORS para todas as respostas
    cors_headers = {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Headers': 'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token',
        'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE,OPTIONS',
        'Content-Type': 'application/json'
    }
    
    # Tratar requisições OPTIONS (preflight CORS)
    if event.get('httpMethod') == 'OPTIONS':
        return {
            'statusCode': 200,
            'headers': cors_headers,
            'body': json.dumps({'message': 'CORS preflight successful'})
        }
    
    try:
        # Extrair o body da requisição
        if 'body' not in event or not event['body']:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Bad Request',
                    'message': 'Body da requisição é obrigatório'
                }, ensure_ascii=False)
            }
        
        # Parse do JSON do body
        try:
            if isinstance(event['body'], str):
                pedido_data = json.loads(event['body'])
            else:
                pedido_data = event['body']
        except json.JSONDecodeError as e:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid JSON',
                    'message': f'Erro ao fazer parse do JSON: {str(e)}'
                }, ensure_ascii=False)
            }
        
        # Validação dos campos obrigatórios
        required_fields = ['pedidoId', 'clienteId', 'itens']
        for field in required_fields:
            if field not in pedido_data or not pedido_data[field]:
                return {
                    'statusCode': 400,
                    'headers': cors_headers,
                    'body': json.dumps({
                        'error': 'Missing Required Field',
                        'message': f'Campo obrigatório ausente ou vazio: {field}'
                    }, ensure_ascii=False)
                }
        
        # Validar se itens é uma lista não vazia
        if not isinstance(pedido_data['itens'], list) or len(pedido_data['itens']) == 0:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid Items',
                    'message': 'Campo "itens" deve ser uma lista não vazia'
                }, ensure_ascii=False)
            }
        
        # Validar estrutura dos itens
        for i, item in enumerate(pedido_data['itens']):
            if not isinstance(item, dict):
                return {
                    'statusCode': 400,
                    'headers': cors_headers,
                    'body': json.dumps({
                        'error': 'Invalid Item Structure',
                        'message': f'Item {i+1} deve ser um objeto'
                    }, ensure_ascii=False)
                }
            
            if 'produto' not in item or not item['produto']:
                return {
                    'statusCode': 400,
                    'headers': cors_headers,
                    'body': json.dumps({
                        'error': 'Missing Product',
                        'message': f'Item {i+1} deve ter um produto válido'
                    }, ensure_ascii=False)
                }
            
            if 'quantidade' in item:
                try:
                    quantidade = int(item['quantidade'])
                    if quantidade <= 0:
                        return {
                            'statusCode': 400,
                            'headers': cors_headers,
                            'body': json.dumps({
                                'error': 'Invalid Quantity',
                                'message': f'Quantidade do item {i+1} deve ser positiva'
                            }, ensure_ascii=False)
                        }
                except (ValueError, TypeError):
                    return {
                        'statusCode': 400,
                        'headers': cors_headers,
                        'body': json.dumps({
                            'error': 'Invalid Quantity Type',
                            'message': f'Quantidade do item {i+1} deve ser um número'
                        }, ensure_ascii=False)
                    }
        
        # Adicionar metadados do pedido
        pedido_formatado = {
            'pedidoId': str(pedido_data['pedidoId']).strip(),
            'clienteId': str(pedido_data['clienteId']).strip(),
            'itens': pedido_data['itens'],
            'origem': 'API_GATEWAY',
            'timestamp': datetime.utcnow().isoformat() + "Z"
        }
        
        print(f"Pedido formatado: {json.dumps(pedido_formatado, ensure_ascii=False)}")
        
        # Enviar para a fila SQS FIFO
        try:
            # Gerar ID único para deduplicação
            deduplication_id = f"api-{pedido_formatado['pedidoId']}-{uuid.uuid4()}"
            
            response = sqs.send_message(
                QueueUrl=SQS_FIFO_PEDIDOS_URL,
                MessageBody=json.dumps(pedido_formatado, ensure_ascii=False),
                MessageGroupId=str(pedido_formatado['pedidoId']),
                MessageDeduplicationId=deduplication_id
            )
            
            print(f"Pedido {pedido_formatado['pedidoId']} enviado para SQS FIFO. MessageId: {response['MessageId']}")
            
            return {
                'statusCode': 200,
                'headers': cors_headers,
                'body': json.dumps({
                    'success': True,
                    'message': 'Pedido recebido e enviado para processamento',
                    'pedidoId': pedido_formatado['pedidoId'],
                    'messageId': response['MessageId'],
                    'timestamp': pedido_formatado['timestamp']
                }, ensure_ascii=False)
            }
            
        except Exception as sqs_error:
            print(f"Erro ao enviar mensagem para SQS: {str(sqs_error)}")
            return {
                'statusCode': 500,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'SQS Error',
                    'message': f'Erro ao enviar pedido para fila: {str(sqs_error)}'
                }, ensure_ascii=False)
            }
    
    except Exception as e:
        print(f"Erro geral no processamento: {str(e)}")
        return {
            'statusCode': 500,
            'headers': cors_headers,
            'body': json.dumps({
                'error': 'Internal Server Error',
                'message': f'Erro interno: {str(e)}'
            }, ensure_ascii=False)
        }