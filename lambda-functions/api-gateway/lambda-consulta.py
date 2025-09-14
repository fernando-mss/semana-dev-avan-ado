import boto3
import os
from boto3.dynamodb.conditions import Key
from decimal import Decimal
import json

# Variáveis de ambiente
DYNAMODB_TABLE_NAME = os.environ['DYNAMODB_TABLE_NAME']

# Clientes AWS
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(DYNAMODB_TABLE_NAME)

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
        # Parâmetros de consulta (query parameters)
        query_params = event.get('queryStringParameters') or {}
        limit = int(query_params.get('limit', 20))  # Padrão 20 itens
        
        # Validar limite
        if limit < 1:
            limit = 1
        elif limit > 100:
            limit = 100  # Máximo 100 itens por consulta
        
        print(f"Consultando até {limit} pedidos no DynamoDB")
        
        # Consultar os pedidos
        response = table.scan(
            Limit=limit,
            # Não podemos usar ScanIndexForward no scan, apenas no query
        )
        
        items = response.get('Items', [])
        print(f"Encontrados {len(items)} pedidos no DynamoDB")
        
        # Ordenar por timestamp se disponível (mais recentes primeiro)
        if items:
            try:
                items = sorted(
                    items, 
                    key=lambda x: x.get('timestamp', x.get('timestampSalvamento', '')), 
                    reverse=True
                )
                print("Pedidos ordenados por timestamp (mais recentes primeiro)")
            except Exception as sort_error:
                print(f"Erro ao ordenar pedidos: {str(sort_error)}")
                # Se não conseguir ordenar, mantém ordem original
        
        # Função para converter Decimal para tipos compatíveis com JSON
        def convert_decimal(obj):
            if isinstance(obj, Decimal):
                # Converter para int se for número inteiro, senão float
                return int(obj) if obj % 1 == 0 else float(obj)
            elif isinstance(obj, list):
                return [convert_decimal(item) for item in obj]
            elif isinstance(obj, dict):
                return {key: convert_decimal(value) for key, value in obj.items()}
            return obj
        
        # Converter todos os itens
        converted_items = []
        for item in items:
            try:
                converted_item = convert_decimal(item)
                converted_items.append(converted_item)
            except Exception as convert_error:
                print(f"Erro ao converter item {item.get('pedidoId', 'unknown')}: {str(convert_error)}")
                # Em caso de erro, adiciona item sem conversão (pode causar erro no JSON)
                converted_items.append(item)
        
        # Estatísticas para resposta
        total_items = len(converted_items)
        status_count = {}
        origem_count = {}
        
        for item in converted_items:
            # Contar por status
            status = item.get('statusPedido', 'DESCONHECIDO')
            status_count[status] = status_count.get(status, 0) + 1
            
            # Contar por origem
            origem = item.get('origem', 'DESCONHECIDA')
            origem_count[origem] = origem_count.get(origem, 0) + 1
        
        print(f"Retornando {total_items} pedidos convertidos")
        print(f"Status: {status_count}")
        print(f"Origens: {origem_count}")
        
        # Resposta de sucesso
        response_body = {
            'success': True,
            'data': converted_items,
            'metadata': {
                'total': total_items,
                'limit': limit,
                'statusCount': status_count,
                'origemCount': origem_count,
                'timestamp': datetime.utcnow().isoformat() + "Z"
            }
        }
        
        # Se query parameter 'simple=true', retorna apenas os dados
        if query_params.get('simple', '').lower() == 'true':
            response_body = converted_items
        
        return {
            'statusCode': 200,
            'headers': cors_headers,
            'body': json.dumps(response_body, ensure_ascii=False)
        }

    except Exception as e:
        print(f"Erro ao consultar o DynamoDB: {str(e)}")
        return {
            'statusCode': 500,
            'headers': cors_headers,
            'body': json.dumps({
                'error': 'Internal Server Error',
                'message': f'Erro ao consultar o DynamoDB: {str(e)}',
                'timestamp': datetime.utcnow().isoformat() + "Z"
            }, ensure_ascii=False)
        }

# Importar datetime (esqueci de adicionar no topo)
from datetime import datetime