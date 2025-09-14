import json
import os
import boto3
from botocore.exceptions import ClientError
from datetime import datetime
import re

# Variáveis de ambiente
S3_BUCKET_NAME = os.environ['S3_BUCKET_NAME']

# Clientes AWS
s3_client = boto3.client('s3')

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
                request_data = json.loads(event['body'])
            else:
                request_data = event['body']
        except json.JSONDecodeError as e:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid JSON',
                    'message': f'Erro ao fazer parse do JSON: {str(e)}'
                }, ensure_ascii=False)
            }
        
        # Validar se o filename foi fornecido
        if 'filename' not in request_data or not request_data['filename']:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Missing Filename',
                    'message': 'Campo "filename" é obrigatório'
                }, ensure_ascii=False)
            }
        
        original_filename = request_data['filename'].strip()
        
        # Validar e sanitizar nome do arquivo
        if not original_filename:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid Filename',
                    'message': 'Nome do arquivo não pode estar vazio'
                }, ensure_ascii=False)
            }
        
        # Validar extensão do arquivo
        if not original_filename.lower().endswith('.json'):
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Invalid File Type',
                    'message': 'Apenas arquivos .json são aceitos'
                }, ensure_ascii=False)
            }
        
        # Validar tamanho do nome do arquivo
        if len(original_filename) > 100:
            return {
                'statusCode': 400,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'Filename Too Long',
                    'message': 'Nome do arquivo muito longo (máximo 100 caracteres)'
                }, ensure_ascii=False)
            }
        
        # Sanitizar nome do arquivo (remover caracteres especiais)
        # Manter apenas letras, números, pontos, hífens e underscores
        safe_basename = re.sub(r'[^a-zA-Z0-9._-]', '_', original_filename)
        
        # Adicionar timestamp para evitar conflitos e organizar arquivos
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        file_extension = '.json'
        filename_without_ext = safe_basename.replace(file_extension, '')
        
        # Formato final: YYYYMMDD_HHMMSS_nome-original.json
        safe_filename = f"{timestamp}_{filename_without_ext}{file_extension}"
        
        print(f"Gerando URL pré-assinada para arquivo: {safe_filename}")
        
        # Parâmetros opcionais
        expiration_time = int(request_data.get('expiresIn', 300))  # Padrão 5 minutos
        
        # Validar tempo de expiração (entre 60 segundos e 1 hora)
        if expiration_time < 60:
            expiration_time = 60
        elif expiration_time > 3600:
            expiration_time = 3600
        
        try:
            # Gerar URL pré-assinada para PUT (upload)
            presigned_url = s3_client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': S3_BUCKET_NAME,
                    'Key': safe_filename,
                    'ContentType': 'application/json',
                    'ServerSideEncryption': 'AES256'  # Criptografia no lado do servidor
                },
                ExpiresIn=expiration_time
            )
            
            print(f"URL pré-assinada gerada com sucesso para: {safe_filename}")
            print(f"Expira em: {expiration_time} segundos")
            
            # Calcular tempo de expiração em formato ISO
            from datetime import timedelta
            expiration_datetime = datetime.utcnow() + timedelta(seconds=expiration_time)
            
            return {
                'statusCode': 200,
                'headers': cors_headers,
                'body': json.dumps({
                    'success': True,
                    'url': presigned_url,
                    'filename': safe_filename,
                    'originalFilename': original_filename,
                    'bucket': S3_BUCKET_NAME,
                    'expiresIn': expiration_time,
                    'expiresAt': expiration_datetime.isoformat() + "Z",
                    'contentType': 'application/json',
                    'method': 'PUT',
                    'timestamp': datetime.utcnow().isoformat() + "Z"
                }, ensure_ascii=False)
            }
            
        except ClientError as s3_error:
            print(f"Erro do S3 ao gerar URL pré-assinada: {str(s3_error)}")
            
            # Verificar se é erro de permissão ou bucket
            error_code = s3_error.response.get('Error', {}).get('Code', 'Unknown')
            
            if error_code == 'NoSuchBucket':
                error_message = f'Bucket {S3_BUCKET_NAME} não existe'
            elif error_code == 'AccessDenied':
                error_message = 'Acesso negado ao bucket S3'
            else:
                error_message = f'Erro S3: {str(s3_error)}'
            
            return {
                'statusCode': 500,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'S3 Error',
                    'message': error_message,
                    'errorCode': error_code
                }, ensure_ascii=False)
            }
        
        except Exception as general_s3_error:
            print(f"Erro geral do S3: {str(general_s3_error)}")
            return {
                'statusCode': 500,
                'headers': cors_headers,
                'body': json.dumps({
                    'error': 'S3 Service Error',
                    'message': f'Erro no serviço S3: {str(general_s3_error)}'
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