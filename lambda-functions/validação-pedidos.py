import json
import os
import boto3
from datetime import datetime

# Variáveis de ambiente
EVENT_BUS_NAME = os.environ['EVENT_BUS_NAME']

# Clientes AWS
event_bridge = boto3.client('events')

def lambda_handler(event, context):
    print(f"Evento SQS (validação de pedidos) recebido: {json.dumps(event, default=str)}")
    
    processed_count = 0
    failed_count = 0
    
    for record in event['Records']:
        pedido_id = None
        try:
            # Parse do pedido que vem da SQS FIFO
            pedido_data_str = record['body']
            pedido_data = json.loads(pedido_data_str)
            pedido_id = pedido_data.get('pedidoId')
            
            print(f"Processando pedido do SQS: {json.dumps(pedido_data, default=str, ensure_ascii=False)}")

            # Validação básica dos campos obrigatórios
            required_fields = ['pedidoId', 'clienteId']
            missing_fields = []
            
            for field in required_fields:
                if not pedido_data.get(field) or str(pedido_data.get(field)).strip() == '':
                    missing_fields.append(field)
            
            if missing_fields:
                error_msg = f"Campos obrigatórios ausentes ou vazios: {', '.join(missing_fields)}"
                print(f"Erro de validação no pedido {pedido_id}: {error_msg}")
                failed_count += 1
                # Para campos obrigatórios ausentes, não reprocessamos
                continue

            # Validação dos itens
            itens = pedido_data.get('itens')
            if not itens or not isinstance(itens, list) or len(itens) == 0:
                print(f"Erro de validação: Pedido {pedido_id} não possui 'itens' válidos.")
                failed_count += 1
                # Para itens inválidos, não reprocessamos
                continue

            # Validar estrutura detalhada dos itens
            itens_validos = []
            itens_invalidos = []
            
            for i, item in enumerate(itens):
                item_errors = []
                
                # Verificar se é um dicionário
                if not isinstance(item, dict):
                    item_errors.append(f"Item {i+1} não é um objeto válido")
                    itens_invalidos.append(f"Item {i+1}: não é objeto")
                    continue
                
                # Verificar produto (obrigatório)
                produto = item.get('produto')
                if not produto or str(produto).strip() == '':
                    item_errors.append("produto ausente ou vazio")
                
                # Verificar quantidade (se existir, deve ser número positivo)
                quantidade = item.get('quantidade')
                if quantidade is not None:
                    try:
                        quantidade_num = int(quantidade)
                        if quantidade_num <= 0:
                            item_errors.append("quantidade deve ser positiva")
                        else:
                            # Normalizar quantidade como inteiro
                            item['quantidade'] = quantidade_num
                    except (ValueError, TypeError):
                        item_errors.append("quantidade deve ser um número")
                else:
                    # Se quantidade não existe, definir como 1
                    item['quantidade'] = 1
                
                # Normalizar produto (remover espaços extras)
                if produto:
                    item['produto'] = str(produto).strip()
                
                if item_errors:
                    itens_invalidos.append(f"Item {i+1}: {', '.join(item_errors)}")
                    print(f"Item {i+1} inválido no pedido {pedido_id}: {item_errors}")
                else:
                    itens_validos.append(item)
            
            # Verificar se há pelo menos um item válido
            if not itens_validos:
                error_msg = f"Nenhum item válido encontrado. Problemas: {'; '.join(itens_invalidos)}"
                print(f"Erro de validação no pedido {pedido_id}: {error_msg}")
                failed_count += 1
                continue
            
            # Se alguns itens são inválidos, mas há válidos, usar apenas os válidos
            if itens_invalidos:
                print(f"AVISO: Pedido {pedido_id} tinha itens inválidos que foram removidos: {itens_invalidos}")
                pedido_data['itens'] = itens_validos
                pedido_data['itensRemovidosValidacao'] = itens_invalidos

            # Validações adicionais de negócio
            validacao_errors = []
            
            # Validar tamanho do pedidoId
            if len(str(pedido_data['pedidoId'])) > 50:
                validacao_errors.append("pedidoId muito longo (máximo 50 caracteres)")
            
            # Validar tamanho do clienteId
            if len(str(pedido_data['clienteId'])) > 50:
                validacao_errors.append("clienteId muito longo (máximo 50 caracteres)")
            
            # Validar número de itens (máximo 20 por pedido)
            if len(itens_validos) > 20:
                validacao_errors.append(f"muitos itens no pedido ({len(itens_validos)}). Máximo: 20")
            
            # Validar produtos duplicados
            produtos_vistos = set()
            produtos_duplicados = []
            for item in itens_validos:
                produto_lower = item['produto'].lower()
                if produto_lower in produtos_vistos:
                    produtos_duplicados.append(item['produto'])
                produtos_vistos.add(produto_lower)
            
            if produtos_duplicados:
                print(f"AVISO: Pedido {pedido_id} tem produtos duplicados: {produtos_duplicados}")
                # Não é um erro crítico, apenas aviso
            
            # Se há erros críticos de validação, falhar
            if validacao_errors:
                error_msg = f"Erros de validação: {'; '.join(validacao_errors)}"
                print(f"Erro de validação no pedido {pedido_id}: {error_msg}")
                failed_count += 1
                continue

            print(f"Pedido {pedido_id} validado com sucesso. {len(itens_validos)} itens válidos.")
            
            # Adicionar metadados de validação
            if 'timestamp' not in pedido_data:
                pedido_data['timestamp'] = datetime.utcnow().isoformat() + "Z"
            
            pedido_data['timestampValidacao'] = datetime.utcnow().isoformat() + "Z"
            pedido_data['statusValidacao'] = 'VALIDADO'
            
            # Adicionar estatísticas
            pedido_data['estatisticasValidacao'] = {
                'totalItensOriginais': len(itens),
                'totalItensValidos': len(itens_validos),
                'totalItensRemovidos': len(itens_invalidos),
                'temProdutosDuplicados': len(produtos_duplicados) > 0
            }

            # Publicar evento no EventBridge
            try:
                response = event_bridge.put_events(
                    Entries=[{
                        'Source': 'lab.aula1.pedidos.validacao',
                        'DetailType': 'NovoPedidoValidado',
                        'Detail': json.dumps(pedido_data, ensure_ascii=False),
                        'EventBusName': EVENT_BUS_NAME
                    }]
                )
                
                print(f"Evento publicado no EventBridge: {json.dumps(response, default=str)}")

                # Verificar se houve falhas na publicação
                if response['FailedEntryCount'] > 0:
                    failed_entries = [entry for entry in response['Entries'] if 'ErrorCode' in entry]
                    error_msg = f"Falha ao publicar evento no EventBridge: {failed_entries}"
                    print(error_msg)
                    failed_count += 1
                    # Para falhas do EventBridge, relançamos para reprocessamento
                    raise Exception(error_msg)
                
                print(f"Pedido {pedido_id} validado e evento publicado com sucesso. EventId: {response['Entries'][0]['EventId']}")
                processed_count += 1
                
            except Exception as eventbridge_error:
                print(f"Erro ao publicar evento para pedido {pedido_id}: {str(eventbridge_error)}")
                failed_count += 1
                # Para erros do EventBridge, relançamos exceção para reprocessamento
                raise eventbridge_error

        except json.JSONDecodeError as je:
            print(f"Erro de JSON ao processar registro {record.get('messageId', 'unknown')}: {str(je)}")
            print(f"Body problemático: {record.get('body', 'N/A')[:500]}...")
            failed_count += 1
            # Para erros de JSON, relançamos para que vá para DLQ
            raise je
            
        except Exception as e:
            error_msg = f"Erro geral ao processar registro {record.get('messageId', 'unknown')}"
            if pedido_id:
                error_msg += f" (pedidoId: {pedido_id})"
            error_msg += f": {str(e)}"
            
            print(error_msg)
            failed_count += 1
            # Relançar exceção para que SQS possa reprocessar ou enviar para DLQ
            raise e
    
    # Log do resultado final
    total_records = len(event['Records'])
    print(f"Processamento de validação concluído:")
    print(f"- Processados com sucesso: {processed_count}/{total_records}")
    print(f"- Falharam na validação: {failed_count}")
    
    # Se todos falharam por validação (não por erro de sistema), ainda retornamos sucesso
    # pois a função executou corretamente, apenas os dados eram inválidos
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Processamento de validação de pedidos concluído',
            'processed': processed_count,
            'failed': failed_count,
            'total': total_records
        }, ensure_ascii=False)
    }