# Configuração das EventBridge Rules

## Visão Geral

Este documento detalha a configuração das 3 rules do EventBridge necessárias para o sistema de pedidos. Estas rules fazem o roteamento dos eventos para as filas SQS correspondentes.

## Rules a Criar

### 1. novo-pedido-validado-rule

**Propósito**: Captura eventos de pedidos que foram validados com sucesso

- **Nome**: `novo-pedido-validado-rule`
- **Event Bus**: `lab-eventbridge-bus`
- **Status**: Enabled

**Event Pattern**:
```json
{
  "source": ["lab.aula1.pedidos.validacao"],
  "detail-type": ["NovoPedidoValidado"]
}
```

**Target**:
- **Tipo**: SQS Queue
- **Fila**: `sqs-salvar-pedidos.fifo`
- **Message Group ID**: `novo-pedido-validado`

### 2. altera-pedido-rule

**Propósito**: Captura eventos de solicitações de alteração de pedidos

- **Nome**: `altera-pedido-rule`
- **Event Bus**: `lab-eventbridge-bus`
- **Status**: Enabled

**Event Pattern**:
```json
{
  "source": ["lab.aula4.operacoes"],
  "detail-type": ["AlterarPedido"]
}
```

**Target**:
- **Tipo**: SQS Queue
- **Fila**: `sqs-altera-pedidos.fifo`
- **Message Group ID**: `altera-pedido`

### 3. cancela-pedido-rule

**Propósito**: Captura eventos de solicitações de cancelamento de pedidos

- **Nome**: `cancela-pedido-rule`
- **Event Bus**: `lab-eventbridge-bus`
- **Status**: Enabled

**Event Pattern**:
```json
{
  "source": ["lab.aula4.operacoes"],
  "detail-type": ["CancelarPedido"]
}
```

**Target**:
- **Tipo**: SQS Queue
- **Fila**: `sqs-cancela-pedidos.fifo`
- **Message Group ID**: `cancela-pedido`

## Pré-requisitos

Antes de criar as rules, certifique-se de que os seguintes recursos existem:

- [ ] EventBridge custom bus: `lab-eventbridge-bus`
- [ ] Fila SQS: `sqs-salvar-pedidos.fifo`
- [ ] Fila SQS: `sqs-altera-pedidos.fifo`
- [ ] Fila SQS: `sqs-cancela-pedidos.fifo`
- [ ] Permissões IAM entre EventBridge e SQS

## Passos para Criação (Console AWS)

### Para cada rule:

1. Acesse **Amazon EventBridge** no console AWS
2. Clique em **Rules**
3. Clique em **Create rule**
4. Configurações básicas:
   - Name: [nome da rule]
   - Event bus: `lab-eventbridge-bus`
   - Rule type: Rule with an event pattern
5. Event pattern: Cole o JSON correspondente
6. Targets:
   - Target type: AWS service
   - Service: SQS queue
   - Queue: [fila correspondente]
   - Message group ID: [conforme especificado]
7. Clique em **Create rule**

## Exemplos de Eventos

### Evento: NovoPedidoValidado

```json
{
  "version": "0",
  "id": "12345678-1234-1234-1234-123456789012",
  "detail-type": "NovoPedidoValidado",
  "source": "lab.aula1.pedidos.validacao",
  "account": "123456789012",
  "time": "2025-01-01T12:00:00Z",
  "region": "us-east-1",
  "detail": {
    "pedidoId": "PED001",
    "clienteId": "CLI001",
    "itens": [
      {
        "produto": "Notebook Dell",
        "quantidade": 1
      }
    ],
    "origem": "API_GATEWAY",
    "timestamp": "2025-01-01T12:00:00Z",
    "timestampValidacao": "2025-01-01T12:00:01Z",
    "statusValidacao": "VALIDADO"
  }
}
```

### Evento: AlterarPedido

```json
{
  "version": "0",
  "id": "12345678-1234-1234-1234-123456789012",
  "detail-type": "AlterarPedido",
  "source": "lab.aula4.operacoes",
  "account": "123456789012",
  "time": "2025-01-01T12:30:00Z",
  "region": "us-east-1",
  "detail": {
    "pedidoId": "PED001",
    "novosItens": [
      {
        "produto": "Smartphone Samsung",
        "quantidade": 2
      }
    ],
    "timestamp": "2025-01-01T12:30:00Z"
  }
}
```

### Evento: CancelarPedido

```json
{
  "version": "0",
  "id": "12345678-1234-1234-1234-123456789012",
  "detail-type": "CancelarPedido",
  "source": "lab.aula4.operacoes",
  "account": "123456789012",
  "time": "2025-01-01T12:45:00Z",
  "region": "us-east-1",
  "detail": {
    "pedidoId": "PED001",
    "timestamp": "2025-01-01T12:45:00Z"
  }
}
```

## Comandos AWS CLI (Alternativo)

Se preferir usar AWS CLI ao invés do console:

### Criar Rule

```bash
aws events put-rule \
  --name novo-pedido-validado-rule \
  --event-bus-name lab-eventbridge-bus \
  --event-pattern '{"source":["lab.aula1.pedidos.validacao"],"detail-type":["NovoPedidoValidado"]}' \
  --description "Rule para capturar eventos de novos pedidos validados"
```

### Adicionar Target

```bash
aws events put-targets \
  --rule novo-pedido-validado-rule \
  --event-bus-name lab-eventbridge-bus \
  --targets Id=1,Arn=arn:aws:sqs:REGION:ACCOUNT_ID:sqs-salvar-pedidos.fifo,SqsParameters='{MessageGroupId=novo-pedido-validado}'
```

**Importante**: Substitua `REGION` e `ACCOUNT_ID` pelos valores corretos.

## Monitoramento

### Métricas CloudWatch Importantes

- **SuccessfulInvocations**: Número de eventos processados com sucesso
- **FailedInvocations**: Número de falhas na entrega
- **MatchedEvents**: Número de eventos que matched com a rule

### Alarmes Recomendados

1. **Falhas de Invocação**:
   - Métrica: `FailedInvocations`
   - Threshold: > 0
   - Ação: Notificar equipe

2. **Volume Baixo de Eventos**:
   - Métrica: `MatchedEvents`
   - Threshold: < volume esperado
   - Ação: Investigar possíveis problemas

## Troubleshooting

### Rule não está sendo triggerada

**Possíveis causas**:
- Event pattern incorreto
- Event bus incorreto
- Rule desabilitada
- Eventos não estão sendo publicados

**Soluções**:
1. Verificar logs do CloudWatch da Lambda que publica o evento
2. Verificar se a rule está habilitada
3. Testar o event pattern manualmente
4. Verificar se o custom bus existe

### Mensagens não chegam na fila SQS

**Possíveis causas**:
- Permissões IAM incorretas
- ARN da fila incorreto
- Fila não existe
- Message Group ID incorreto

**Soluções**:
1. Verificar se a fila SQS existe
2. Verificar permissões entre EventBridge e SQS
3. Verificar ARN da fila no target
4. Verificar DLQ da fila SQS

### Como testar as rules

1. **Via Console EventBridge**:
   - Use "Send custom event" para testar
   - Simule eventos com os patterns exatos

2. **Via Logs**:
   - Verificar CloudWatch Logs das Lambdas
   - Procurar por eventos publicados

3. **Via SQS**:
   - Verificar se mensagens chegam nas filas
   - Verificar DLQs para mensagens com erro

## Permissões IAM Necessárias

O EventBridge precisa de permissão para enviar mensagens para as filas SQS. Exemplo de policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "events.amazonaws.com"
      },
      "Action": "sqs:SendMessage",
      "Resource": [
        "arn:aws:sqs:REGION:ACCOUNT_ID:sqs-salvar-pedidos.fifo",
        "arn:aws:sqs:REGION:ACCOUNT_ID:sqs-altera-pedidos.fifo",
        "arn:aws:sqs:REGION:ACCOUNT_ID:sqs-cancela-pedidos.fifo"
      ]
    }
  ]
}
```

Esta policy deve ser anexada às filas SQS como resource-based policy.