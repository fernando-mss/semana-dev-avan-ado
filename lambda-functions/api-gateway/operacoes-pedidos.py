import json
import os
import boto3
from datetime import datetime

# Variáveis de ambiente
EVENT_BUS_NAME = os.environ['EVENT_BUS_NAME']

# Clientes AWS
event_bridge = boto3.client('events')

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
                operacao_data = json.loads(event['body'])
            else:
                operacao_data = event['body']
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
        if 'operacao' not in operacao_data or 'pedidoId' not in operacao_data:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Missing Required Fields',
                    'message': 'Campos "operacao" e "pedidoId" são obrigatórios'
                }, ensure_ascii=False)
            }
        
        operacao = operacao_data['operacao'].lower().strip()
        pedido_id = str(operacao_data['pedidoId']).strip()
        
        if not pedido_id:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid Pedido ID',
                    'message': 'pedidoId não pode estar vazio'
                }, ensure_ascii=False)
            }
        
        print(f"Processando operação '{operacao}' para pedido '{pedido_id}'")
        
        # Processar baseado no tipo de operação
        if operacao == 'alterar':
            if 'novosItens' not in operacao_data:
                return {
                    'statusCode': 400,
                    'headers': cors_headers,
                    'body': json.dumps({
                        'error': 'Missing Required Field',
                        'message': 'Campo "novosItens" é obrigatório para alteração'
                    }, ensure_ascii=False)
                }
            
            # Validar novosItens
            novos_itens = operacao_data['novosItens']
            if not isinstance(novos_itens, list) or len(novos_itens) == 0:
                return {
                    'statusCode': 400,
                    'headers': cors_headers,
                    'body': json.dumps({
                        'error': 'Invalid Items',
                        'message': 'novosItens deve ser uma lista não vazia'
                    }, ensure_ascii=False)
                }
            
            # Validar estrutura dos novos itens
            for i, item in enumerate(novos_itens):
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
            
            # Publicar evento de alteração no EventBridge
            event_detail = {
                'pedidoId': pedido_id,
                'novosItens': novos_itens,
                'timestamp': datetime.utcnow().isoformat() + "Z"
            }
            
            response = event_bridge.put_events(
                Entries=[{
                    'Source': 'lab.aula4.operacoes',
                    'DetailType': 'AlterarPedido',
                    'Detail': json.dumps(event_detail, ensure_ascii=False),
                    'EventBusName': EVENT_BUS_NAME
                }]
            )
            
            message = f'Solicitação de alteração do pedido {pedido_id} enviada com sucesso'
            
        elif operacao == 'cancelar':
            # Publicar evento de cancelamento no EventBridge
            event_detail = {
                'pedidoId': pedido_id,
                'timestamp': datetime.utcnow().isoformat() + "Z"
            }
            
            response = event_bridge.put_events(
                Entries=[{
                    'Source': 'lab.aula4.operacoes',
                    'DetailType': 'CancelarPedido',
                    'Detail': json.dumps(event_detail, ensure_ascii=False),
                    'EventBusName': EVENT_BUS_NAME
                }]
            )
            
            message = f'Solicitação de cancelamento do pedido {pedido_id} enviada com sucesso'
            
        else:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid Operation',
                    'message': 'Operação deve ser "alterar" ou "cancelar"'
                }, ensure_ascii=False)
            }
        
        # Verificar se houve falhas na publicação do evento
        if response['FailedEntryCount'] > 0:
            failed_entries = [entry for entry in response['Entries'] if 'ErrorCode' in entry]
            print(f"Falha ao publicar evento: {failed_entries}")
            
            return {
                'statusCode': 500,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'EventBridge Error',
                    'message': 'Falha ao publicar evento no EventBridge',
                    'details': failed_entries
                }, ensure_ascii=False)
            }
        
        print(f"Evento publicado no EventBridge com sucesso: {response}")
        
        return {
            'statusCode': 200,
            'headers': cors_headers,
            'body': json.dumps({
                'success': True,
                'message': message,
                'pedidoId': pedido_id,
                'operacao': operacao,
                'eventId': response['Entries'][0]['EventId'],
                'timestamp': datetime.utcnow().isoformat() + "Z"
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