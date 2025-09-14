# Sistema de Pedidos - Semana do Desenvolvedor

## Introdução

Este projeto vai além dos laboratórios básicos da Semana do Desenvolvedor, implementando um sistema de produção completo com arquitetura orientada a eventos. Enquanto os labs tradicionais focam em componentes isolados, aqui integramos múltiplos serviços AWS para criar um fluxo end-to-end robusto.

**Diferenciais desta implementação:**
- **Frontend funcional** com interface real de usuário
- **Validação robusta** de dados em múltiplas camadas  
- **Arquitetura orientada a eventos** usando EventBridge para desacoplamento
- **Dead Letter Queues** para tratamento de falhas
- **Operações CRUD completas** (Criar, Alterar, Cancelar, Consultar)
- **Upload de arquivos** com processamento em lote via S3
- **Monitoramento** e observabilidade integrados

Este sistema demonstra como construir uma aplicação real que pode processar milhares de pedidos simultaneamente, com tratamento adequado de erros e recuperação automática.

---

Este projeto implementa um sistema completo de gestão de pedidos utilizando AWS, com arquitetura orientada a eventos usando EventBridge, SQS, Lambda, DynamoDB e S3.

## Arquitetura do Sistema

O sistema possui três fluxos principais:

1. **Fluxo de Pedidos via API**: Frontend → API Gateway → Lambda → SQS → Validação → EventBridge → Salvamento no DynamoDB
2. **Fluxo de Upload S3**: Frontend → Lambda (Presigned URL) → S3 → SNS → SQS → Processamento → Validação de Pedidos
3. **Fluxo de Operações**: Frontend → API Gateway → Lambda → EventBridge → Processamento (Alterar/Cancelar)

## Estrutura do Projeto

```
semana-desenvolvedor-pedidos/
├── frontend/
│   ├── index.html
│   ├── script.js
│   ├── style.css
│   └── exemplo-pedidos.json
├── lambda-functions/
│   ├── api-gateway/
│   │   ├── processar-pedidos.py
│   │   ├── operacoes-pedidos.py
│   │   ├── lambda-consulta.py
│   │   └── presigned-url.py
│   ├── eventbridge-processors/
│   │   ├── salvar-pedido.py
│   │   ├── altera-pedido.py
│   │   └── cancela-pedido.py
│   ├── s3-processors/
│   │   └── validacao-arquivos.py
│   └── validacao-pedidos.py
├── eventbridge-rules/
│   └── eventbridge-rules-config.md
└── README.md
```

## Pré-requisitos

- Conta AWS ativa
- Conhecimento básico de AWS Console
- Editor de texto para códigos

## Passo 1: Criar Recursos Base

### 1.1 Criar EventBridge Custom Bus

1. Acesse o serviço **Amazon EventBridge** no console AWS
2. Clique em **Event buses** no menu lateral
3. Clique em **Create event bus**
4. Nome: `lab-eventbridge-bus`
5. Clique em **Create**

### 1.2 Criar Tabelas DynamoDB

#### Tabela de Pedidos
1. Acesse o serviço **DynamoDB**
2. Clique em **Create table**
3. Configurações:
   - Table name: `tabela-pedidos`
   - Partition key: `pedidoId` (String)
   - Deixe as outras opções como padrão
4. Clique em **Create table**

#### Tabela de Validação de Arquivos
1. Clique novamente em **Create table**
2. Configurações:
   - Table name: `tabela-arquivos-validacao`
   - Partition key: `nomeArquivo` (String)
   - Deixe as outras opções como padrão
3. Clique em **Create table**

### 1.3 Criar Bucket S3

1. Acesse o serviço **S3**
2. Clique em **Create bucket**
3. Configurações:
   - Bucket name: `bucket-pedidos-lab-SEU-NOME` (deve ser único globalmente)
   - Region: us-east-1 (ou sua região preferida)
   - Deixe outras configurações como padrão
4. Clique em **Create bucket**

### 1.4 Criar Tópico SNS

1. Acesse o serviço **Simple Notification Service (SNS)**
2. Clique em **Topics**
3. Clique em **Create topic**
4. Configurações:
   - Type: Standard
   - Name: `topic-notificacoes`
5. Clique em **Create topic**
6. **Anote o ARN** que aparecerá (será usado nas Lambdas)

## Passo 2: Criar Filas SQS

### 2.1 Fila Principal de Pedidos (FIFO)

1. Acesse o serviço **Simple Queue Service (SQS)**
2. Clique em **Create queue**
3. Configurações:
   - Type: FIFO
   - Name: `sqs-pedidos.fifo`
   - Visibility timeout: 300 seconds
   - Message retention period: 14 days
   - Delivery delay: 0 seconds
   - Receive message wait time: 0 seconds
   - Content-based deduplication: Enabled
4. Clique em **Create queue**
5. **Anote a URL** da fila

### 2.2 Fila de Arquivos S3 (Standard)

1. Clique em **Create queue**
2. Configurações:
   - Type: Standard
   - Name: `sqs-arquivos-s3`
   - Deixe configurações padrão
3. Clique em **Create queue**

### 2.3 Filas para EventBridge (FIFO)

Crie as seguintes filas FIFO com as mesmas configurações da fila principal:

- `sqs-salvar-pedidos.fifo`
- `sqs-altera-pedidos.fifo`
- `sqs-cancela-pedidos.fifo`

Para cada uma, anote as URLs.

### 2.4 Criar Dead Letter Queues (DLQs)

Para garantir robustez, crie DLQs para capturar mensagens que falharam:

#### DLQ para sqs-pedidos.fifo
1. Clique em **Create queue**
2. Configurações:
   - Type: FIFO
   - Name: `sqs-pedidos-dlq.fifo`
   - Visibility timeout: 300 seconds
   - Message retention period: 14 days
   - Content-based deduplication: Enabled
3. Clique em **Create queue**

#### DLQ para sqs-arquivos-s3
1. Clique em **Create queue**
2. Configurações:
   - Type: Standard
   - Name: `sqs-arquivos-s3-dlq`
   - Message retention period: 14 days
3. Clique em **Create queue**

#### DLQs para filas EventBridge
Crie as seguintes DLQs FIFO:
- `sqs-salvar-pedidos-dlq.fifo`
- `sqs-altera-pedidos-dlq.fifo`
- `sqs-cancela-pedidos-dlq.fifo`

### 2.5 Configurar DLQs nas Filas Principais

Para cada fila principal, configure sua DLQ:

#### Configurar DLQ para sqs-pedidos.fifo
1. Acesse a fila `sqs-pedidos.fifo`
2. Clique em **Edit**
3. Em **Dead-letter queue**:
   - Enable: Marcado
   - Queue: Selecione `sqs-pedidos-dlq.fifo`
   - Maximum receives: 3
4. Clique em **Save**

#### Configurar DLQ para sqs-arquivos-s3
1. Acesse a fila `sqs-arquivos-s3`
2. Clique em **Edit**
3. Em **Dead-letter queue**:
   - Enable: Marcado
   - Queue: Selecione `sqs-arquivos-s3-dlq`
   - Maximum receives: 3
4. Clique em **Save**

#### Configurar DLQs para filas EventBridge
Repita o processo para cada fila EventBridge:
- `sqs-salvar-pedidos.fifo` → DLQ: `sqs-salvar-pedidos-dlq.fifo`
- `sqs-altera-pedidos.fifo` → DLQ: `sqs-altera-pedidos-dlq.fifo`
- `sqs-cancela-pedidos.fifo` → DLQ: `sqs-cancela-pedidos-dlq.fifo`

**Maximum receives recomendado**: 3 tentativas para todas as filas.

## Passo 3: Configurar Notificações S3

1. Volte ao seu bucket S3
2. Clique na aba **Properties**
3. Role até **Event notifications**
4. Clique em **Create event notification**
5. Configurações:
   - Event name: `s3-upload-notification`
   - Event types: Marque **All object create events**
   - Destination: SNS topic
   - SNS topic: Selecione `topic-notificacoes`
6. Clique em **Save changes**

## Passo 4: Conectar SNS com SQS

1. Volte ao tópico SNS `topic-notificacoes`
2. Clique em **Create subscription**
3. Configurações:
   - Protocol: Amazon SQS
   - Endpoint: Cole a ARN da fila `sqs-arquivos-s3`
4. Clique em **Create subscription**

## Passo 5: Criar Funções Lambda

### IMPORTANTE: Configuração do Handler

**ATENÇÃO**: Por padrão, o Lambda cria funções com handler `lambda_function.lambda_handler`, mas nossos arquivos usam nomes específicos. Para TODAS as funções Lambda, você deve alterar o handler conforme a tabela abaixo:

| Função Lambda | Handler Correto |
|---------------|-----------------|
| processar-pedidos | processar-pedidos.lambda_handler |
| validacao-pedidos | validacao-pedidos.lambda_handler |
| salvar-pedido | salvar-pedido.lambda_handler |
| altera-pedido | altera-pedido.lambda_handler |
| cancela-pedido | cancela-pedido.lambda_handler |
| lambda-consulta | lambda-consulta.lambda_handler |
| operacoes-pedidos | operacoes-pedidos.lambda_handler |
| presigned-url | presigned-url.lambda_handler |
| validacao-arquivos | validacao-arquivos.lambda_handler |

### 5.1 Função: processar-pedidos

1. Acesse o serviço **Lambda**
2. Clique em **Create function**
3. Configurações:
   - Function name: `processar-pedidos`
   - Runtime: Python 3.12
   - Architecture: x86_64
4. Clique em **Create function**

#### Configurar Código
1. Substitua o código padrão pelo conteúdo do arquivo `api-gateway/processar-pedidos.py`
2. Clique em **Deploy**

#### Configurar Handler
1. Vá em **Configuration** → **General configuration**
2. Clique em **Edit**
3. Altere o **Handler** para: `processar-pedidos.lambda_handler`
4. Clique em **Save**

#### Configurar Variáveis de Ambiente
1. Vá em **Configuration** → **Environment variables**
2. Clique em **Edit**
3. Adicione:
   - Key: `SQS_FIFO_PEDIDOS_URL`
   - Value: URL da fila `sqs-pedidos.fifo`
4. Clique em **Save**

#### Configurar Permissões
1. Vá em **Configuration** → **Permissions**
2. Clique no nome da Role
3. No IAM, clique em **Add permissions** → **Attach policies**
4. Adicione as policies:
   - `AmazonSQSFullAccess`
5. Clique em **Attach policies**

### 5.2 Função: validacao-pedidos

- **Nome**: `validacao-pedidos`
- **Código**: Conteúdo do arquivo `validacao-pedidos.py`
- **Handler**: `validacao-pedidos.lambda_handler`
- **Timeout**: 60 segundos
- **Variável de ambiente**:
  - `EVENT_BUS_NAME`: `lab-eventbridge-bus`
- **Policies adicionais**:
  - `AmazonEventBridgeFullAccess`

#### Configurar Trigger SQS
1. Clique em **Add trigger**
2. Source: SQS
3. SQS queue: Selecione `sqs-pedidos.fifo`
4. Batch size: 1
5. Clique em **Add**

### 5.3 Função: salvar-pedido

- **Nome**: `salvar-pedido`
- **Código**: Conteúdo do arquivo `eventbridge-processors/salvar-pedido.py`
- **Handler**: `salvar-pedido.lambda_handler`
- **Timeout**: 60 segundos
- **Variável de ambiente**:
  - `DYNAMODB_TABLE_NAME`: `tabela-pedidos`
- **Policies adicionais**:
  - `AmazonDynamoDBFullAccess`

### 5.4 Função: altera-pedido

- **Nome**: `altera-pedido`
- **Código**: Conteúdo do arquivo `eventbridge-processors/altera-pedido.py`
- **Handler**: `altera-pedido.lambda_handler`
- **Timeout**: 60 segundos
- **Variável de ambiente**:
  - `DYNAMODB_TABLE_NAME`: `tabela-pedidos`
- **Policies adicionais**:
  - `AmazonDynamoDBFullAccess`

### 5.5 Função: cancela-pedido

- **Nome**: `cancela-pedido`
- **Código**: Conteúdo do arquivo `eventbridge-processors/cancela-pedido.py`
- **Handler**: `cancela-pedido.lambda_handler`
- **Timeout**: 60 segundos
- **Variável de ambiente**:
  - `DYNAMODB_TABLE_NAME`: `tabela-pedidos`
- **Policies adicionais**:
  - `AmazonDynamoDBFullAccess`

### 5.6 Função: lambda-consulta

- **Nome**: `lambda-consulta`
- **Código**: Conteúdo do arquivo `api-gateway/lambda-consulta.py`
- **Handler**: `lambda-consulta.lambda_handler`
- **Timeout**: 30 segundos
- **Variável de ambiente**:
  - `DYNAMODB_TABLE_NAME`: `tabela-pedidos`
- **Policies adicionais**:
  - `AmazonDynamoDBFullAccess`

### 5.7 Função: operacoes-pedidos

- **Nome**: `operacoes-pedidos`
- **Código**: Conteúdo do arquivo `api-gateway/operacoes-pedidos.py`
- **Handler**: `operacoes-pedidos.lambda_handler`
- **Timeout**: 30 segundos
- **Variável de ambiente**:
  - `EVENT_BUS_NAME`: `lab-eventbridge-bus`
- **Policies adicionais**:
  - `AmazonEventBridgeFullAccess`

### 5.8 Função: presigned-url

- **Nome**: `presigned-url`
- **Código**: Conteúdo do arquivo `api-gateway/presigned-url.py`
- **Handler**: `presigned-url.lambda_handler`
- **Timeout**: 30 segundos
- **Variável de ambiente**:
  - `S3_BUCKET_NAME`: Nome do seu bucket S3
- **Policies adicionais**:
  - `AmazonS3FullAccess`

### 5.9 Função: validacao-arquivos

- **Nome**: `validacao-arquivos`
- **Código**: Conteúdo do arquivo `s3-processors/validacao-arquivos.py`
- **Handler**: `validacao-arquivos.lambda_handler`
- **Timeout**: 300 segundos (5 minutos)
- **Memory**: 512 MB
- **Variáveis de ambiente**:
  - `DYNAMODB_TABLE_NAME`: `tabela-arquivos-validacao`
  - `SNS_TOPIC_ARN`: ARN do tópico SNS
  - `SQS_FIFO_PEDIDOS_URL`: URL da fila `sqs-pedidos.fifo`
- **Policies adicionais**:
  - `AmazonDynamoDBFullAccess`
  - `AmazonSNSFullAccess`
  - `AmazonSQSFullAccess`
  - `AmazonS3FullAccess`

#### Configurar Trigger SQS para validacao-arquivos
1. Clique em **Add trigger**
2. Source: SQS
3. SQS queue: Selecione `sqs-arquivos-s3`
4. Batch size: 1
5. Clique em **Add**

## Passo 6: Configurar Rules do EventBridge

### 6.1 Rule: novo-pedido-validado-rule

1. Acesse **EventBridge**
2. Clique em **Rules**
3. Clique em **Create rule**
4. Configurações:
   - Name: `novo-pedido-validado-rule`
   - Event bus: `lab-eventbridge-bus`
   - Rule type: Rule with an event pattern
5. Em **Event pattern**:
   ```json
   {
     "source": ["lab.aula1.pedidos.validacao"],
     "detail-type": ["NovoPedidoValidado"]
   }
   ```
6. Em **Targets**:
   - Target type: AWS service
   - Service: SQS queue
   - Queue: `sqs-salvar-pedidos.fifo`
   - Message group ID: `novo-pedido-validado`
7. Clique em **Create rule**

### 6.2 Rule: altera-pedido-rule

Repita o processo anterior com:
- **Name**: `altera-pedido-rule`
- **Event pattern**:
  ```json
  {
    "source": ["lab.aula4.operacoes"],
    "detail-type": ["AlterarPedido"]
  }
  ```
- **Target queue**: `sqs-altera-pedidos.fifo`
- **Message group ID**: `altera-pedido`

### 6.3 Rule: cancela-pedido-rule

Repita o processo anterior com:
- **Name**: `cancela-pedido-rule`
- **Event pattern**:
  ```json
  {
    "source": ["lab.aula4.operacoes"],
    "detail-type": ["CancelarPedido"]
  }
  ```
- **Target queue**: `sqs-cancela-pedidos.fifo`
- **Message group ID**: `cancela-pedido`

## Passo 7: Configurar Triggers SQS para EventBridge

Para cada Lambda que processa eventos do EventBridge, adicione o trigger SQS:

### 7.1 salvar-pedido
1. Vá na função `salvar-pedido`
2. **Add trigger** → SQS → `sqs-salvar-pedidos.fifo`
3. Batch size: 1

### 7.2 altera-pedido
1. Vá na função `altera-pedido`
2. **Add trigger** → SQS → `sqs-altera-pedidos.fifo`
3. Batch size: 1

### 7.3 cancela-pedido
1. Vá na função `cancela-pedido`
2. **Add trigger** → SQS → `sqs-cancela-pedidos.fifo`
3. Batch size: 1

## Passo 8: Criar API Gateway

### 8.1 Criar API REST

1. Acesse o serviço **API Gateway**
2. Clique em **Create API**
3. Escolha **REST API** (não private)
4. Clique em **Build**
5. Configurações:
   - API name: `api-pedidos`
   - Description: `API para sistema de pedidos`
   - Endpoint Type: Regional
6. Clique em **Create API**

### 8.2 Habilitar CORS

1. Selecione o resource raiz `/`
2. Clique em **Actions** → **Enable CORS**
3. Configurações:
   - Access-Control-Allow-Origin: `*`
   - Access-Control-Allow-Headers: `Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token`
   - Access-Control-Allow-Methods: Marque todos
4. Clique em **Enable CORS and replace existing CORS headers**

### 8.3 Criar Recursos e Métodos

#### Resource: /pedidos

1. Clique em **Actions** → **Create Resource**
2. Resource Name: `pedidos`
3. Clique em **Create Resource**

4. Com `/pedidos` selecionado, clique em **Actions** → **Create Method**
5. Selecione `POST` e clique na marca de verificação
6. Configurações:
   - Integration type: Lambda Function
   - Use Lambda Proxy integration: **Marcado**
   - Lambda Function: `processar-pedidos`
7. Clique em **Save**
8. Clique em **OK** para dar permissão

#### Resource: /consultar-pedidos

1. Clique em **Actions** → **Create Resource**
2. Resource Name: `consultar-pedidos`
3. Clique em **Create Resource**

4. Crie método `GET`:
   - Integration type: Lambda Function
   - Use Lambda Proxy integration: **Marcado**
   - Lambda Function: `lambda-consulta`

#### Resource: /operacoes

1. Clique em **Actions** → **Create Resource**
2. Resource Name: `operacoes`
3. Clique em **Create Resource**

4. Crie método `POST`:
   - Integration type: Lambda Function
   - Use Lambda Proxy integration: **Marcado**
   - Lambda Function: `operacoes-pedidos`

#### Resource: /presigned-url

1. Clique em **Actions** → **Create Resource**
2. Resource Name: `presigned-url`
3. Clique em **Create Resource**

4. Crie método `POST`:
   - Integration type: Lambda Function
   - Use Lambda Proxy integration: **Marcado**
   - Lambda Function: `presigned-url`

### 8.4 Deploy da API

1. Clique em **Actions** → **Deploy API**
2. Deployment stage: `[New Stage]`
3. Stage name: `dev`
4. Clique em **Deploy**

5. **Anote a URL de invoke** que aparecerá (ex: `https://abc123.execute-api.us-east-1.amazonaws.com/dev`)

## Passo 9: Configurar Frontend

### 9.1 Atualizar URLs no JavaScript

1. Abra o arquivo `frontend/script.js`
2. Substitua as URLs pelos endpoints reais:

```javascript
const API_GATEWAY_URL = 'https://SUA-API-ID.execute-api.us-east-1.amazonaws.com/dev/pedidos';
const PRESIGNED_URL_ENDPOINT = 'https://SUA-API-ID.execute-api.us-east-1.amazonaws.com/dev/presigned-url';
const DYNAMODB_API = 'https://SUA-API-ID.execute-api.us-east-1.amazonaws.com/dev/consultar-pedidos';
const OPERACOES_API = 'https://SUA-API-ID.execute-api.us-east-1.amazonaws.com/dev/operacoes';
```

### 9.2 Testar o Frontend

1. Abra o arquivo `index.html` em um navegador web
2. Teste cada funcionalidade:
   - Enviar pedido via formulário
   - Fazer upload de arquivo JSON (use o exemplo fornecido)
   - Consultar pedidos salvos
   - Alterar pedido existente
   - Cancelar pedido existente

## Passo 10: Monitoramento e Observabilidade

### 10.1 Configurar Alarmes CloudWatch para DLQs

É importante monitorar as DLQs para detectar problemas rapidamente:

1. Acesse **CloudWatch**
2. Clique em **Alarms** → **Create alarm**
3. Clique em **Select metric**
4. Escolha **SQS** → **Queue Metrics**
5. Selecione uma DLQ (ex: `sqs-pedidos-dlq.fifo`)
6. Métrica: `ApproximateNumberOfVisibleMessages`
7. Configurações:
   - Statistic: Maximum
   - Period: 1 minute
   - Threshold: Greater than 0
   - Datapoints to alarm: 1 out of 1
8. Configure notificação SNS se desejar
9. Nome do alarme: `DLQ-sqs-pedidos-dlq-messages`
10. Repita para todas as DLQs

### 10.2 Dashboard CloudWatch

Crie um dashboard para monitorar o sistema:

1. Acesse **CloudWatch** → **Dashboards**
2. Clique em **Create dashboard**
3. Nome: `Sistema-Pedidos-Dashboard`
4. Adicione widgets para:
   - Número de mensagens em cada fila SQS
   - Número de mensagens em cada DLQ
   - Duração de execução das Lambdas
   - Erros das Lambdas
   - Invocações das Lambdas

## Passo 11: Testes de Validação

### 11.1 Teste 1: Envio de Pedido via API

1. Preencha o formulário no frontend
2. Clique em "Enviar Pedido"
3. Verifique se aparece mensagem de sucesso
4. Clique em "Carregar Pedidos" para ver se foi salvo

### 11.2 Teste 2: Upload de Arquivo

1. Use o arquivo `exemplo-pedidos.json` fornecido
2. Faça upload através do frontend
3. Aguarde alguns segundos
4. Clique em "Carregar Pedidos" para ver os novos pedidos

### 11.3 Teste 3: Operações

1. Use um ID de pedido existente
2. Teste alterar o pedido
3. Teste cancelar o pedido
4. Verifique se o status mudou no DynamoDB

### 11.4 Teste 4: Verificação de DLQs

1. Acesse as DLQs no console SQS
2. Verifique se não há mensagens presas
3. Se houver mensagens, investigue os logs das Lambdas
4. Corrija problemas e reprocesse mensagens se necessário

## Passo 12: Troubleshooting

### Problema: Lambda retorna erro 500

**Soluções**:
1. Verifique se o handler está configurado corretamente
2. Verifique se as variáveis de ambiente estão definidas
3. Verifique se as permissões IAM estão corretas
4. Consulte os logs no CloudWatch para detalhes do erro

### Problema: CORS não funciona

**Soluções**:
1. Verifique se CORS está habilitado no API Gateway
2. Verifique se as Lambdas retornam headers CORS corretos
3. Re-faça o deploy da API após habilitar CORS
4. Teste com ferramentas como Postman para isolar o problema

### Problema: EventBridge não funciona

**Soluções**:
1. Verifique se o custom bus `lab-eventbridge-bus` está criado
2. Verifique se as rules estão apontando para o bus correto
3. Verifique se os event patterns estão corretos (JSON válido)
4. Verifique se as filas SQS estão conectadas às rules
5. Consulte os logs das Lambdas para ver se os eventos estão chegando

### Problema: S3 não dispara eventos

**Soluções**:
1. Verifique se a notificação do S3 está configurada corretamente
2. Verifique se o SNS está conectado ao SQS
3. Verifique se a Lambda tem trigger do SQS configurado
4. Teste fazendo upload de um arquivo .json no bucket

### Problema: Mensagens nas DLQs

**Como verificar**:
1. Acesse SQS no console AWS
2. Verifique se há mensagens nas DLQs:
   - `sqs-pedidos-dlq.fifo`
   - `sqs-arquivos-s3-dlq`
   - `sqs-salvar-pedidos-dlq.fifo`
   - `sqs-altera-pedidos-dlq.fifo`
   - `sqs-cancela-pedidos-dlq.fifo`

**Análise de DLQ**:
1. Se houver mensagens na DLQ, clique na fila
2. Clique em **Send and receive messages**
3. Clique em **Poll for messages**
4. Analise o conteúdo da mensagem para identificar o problema

**Soluções**:
1. Mensagens malformadas: Corrigir validação de entrada
2. Erros de permissão: Verificar policies IAM
3. Timeouts: Aumentar timeout das Lambdas
4. Recursos indisponíveis: Verificar se tabelas/filas existem
5. Após corrigir: Mover mensagens de volta para fila principal

### Problema: Pedidos não aparecem no DynamoDB

**Soluções**:
1. Verifique se todas as Lambdas estão configuradas corretamente
2. Verifique logs no CloudWatch de cada Lambda na sequência do fluxo
3. Verifique se as filas SQS estão recebendo mensagens
4. Verifique se as variáveis de ambiente das tabelas DynamoDB estão corretas

### Reprocessar Mensagens das DLQs

Quando identificar e corrigir problemas, reprocesse as mensagens:

#### Método 1: Redrive (Recomendado)
1. Acesse a DLQ no console SQS
2. Clique em **Start DLQ redrive**
3. Destination: Selecione a fila original
4. Maximum receives: 1000 (ou conforme necessário)
5. Clique em **Start redrive**

#### Método 2: Manual
1. Acesse a DLQ no console SQS
2. Clique em **Send and receive messages**
3. Poll for messages
4. Para cada mensagem:
   - Copie o conteúdo
   - Envie para a fila original
   - Delete da DLQ

## Passo 13: Resumo das Configurações

### Variáveis de Ambiente por Lambda

| Lambda | Variáveis de Ambiente |
|--------|----------------------|
| processar-pedidos | SQS_FIFO_PEDIDOS_URL |
| validacao-pedidos | EVENT_BUS_NAME |
| salvar-pedido | DYNAMODB_TABLE_NAME |
| altera-pedido | DYNAMODB_TABLE_NAME |
| cancela-pedido | DYNAMODB_TABLE_NAME |
| lambda-consulta | DYNAMODB_TABLE_NAME |
| operacoes-pedidos | EVENT_BUS_NAME |
| presigned-url | S3_BUCKET_NAME |
| validacao-arquivos | DYNAMODB_TABLE_NAME, SNS_TOPIC_ARN, SQS_FIFO_PEDIDOS_URL |

### Triggers SQS por Lambda

| Lambda | Trigger SQS |
|--------|-------------|
| validacao-pedidos | sqs-pedidos.fifo |
| salvar-pedido | sqs-salvar-pedidos.fifo |
| altera-pedido | sqs-altera-pedidos.fifo |
| cancela-pedido | sqs-cancela-pedidos.fifo |
| validacao-arquivos | sqs-arquivos-s3 |

### Dead Letter Queues (DLQs)

| Fila Principal | DLQ Correspondente | Max Receives |
|----------------|-------------------|--------------|
| sqs-pedidos.fifo | sqs-pedidos-dlq.fifo | 3 |
| sqs-arquivos-s3 | sqs-arquivos-s3-dlq | 3 |
| sqs-salvar-pedidos.fifo | sqs-salvar-pedidos-dlq.fifo | 3 |
| sqs-altera-pedidos.fifo | sqs-altera-pedidos-dlq.fifo | 3 |
| sqs-cancela-pedidos.fifo | sqs-cancela-pedidos-dlq.fifo | 3 |

**Importante**: Monitore as DLQs regularmente. Mensagens nelas indicam problemas no sistema que precisam ser investigados e corrigidos.

## Arquivos de Exemplo

### exemplo-pedidos.json
```json
{
  "lista_pedidos": [
    {
      "id_pedido_arquivo": "PED001",
      "id_cliente_arquivo": "CLI001",
      "itens_pedido_arquivo": [
        {
          "produto": "Notebook Dell Inspiron 15",
          "quantidade": 1
        },
        {
          "produto": "Mouse Wireless Logitech",
          "quantidade": 2
        }
      ]
    },
    {
      "id_pedido_arquivo": "PED002",
      "id_cliente_arquivo": "CLI002",
      "itens_pedido_arquivo": [
        {
          "produto": "Smartphone Samsung Galaxy S24",
          "quantidade": 1
        }
      ]
    }
  ]
}
```

## Limpeza de Recursos

Para evitar custos desnecessários após os testes:

1. Delete todas as funções Lambda
2. Delete as filas SQS (principais e DLQs)
3. Delete o tópico SNS
4. Delete as tabelas DynamoDB
5. Delete o bucket S3 (esvazie primeiro)
6. Delete a API Gateway
7. Delete o EventBridge custom bus e suas rules
8. Delete alarmes CloudWatch criados

## Conclusão

Este sistema demonstra uma arquitetura completa orientada a eventos na AWS, utilizando as melhores práticas de:

- Desacoplamento de componentes
- Processamento assíncrono
- Tratamento de erros e recuperação automática
- Validação de dados em múltiplas camadas
- Segurança (CORS, presigned URLs, validação de entrada)
- Observabilidade (logs CloudWatch, métricas, alarmes)
- Resiliência (Dead Letter Queues, retry automático)

O sistema é escalável e pode processar milhares de pedidos simultaneamente graças ao uso de filas SQS, processamento paralelo das Lambdas e arquitetura orientada a eventos com EventBridge.

**Diferenciais implementados:**
- Sistema de produção real vs laboratório básico
- Frontend funcional integrado
- Fluxos completos de CRUD
- Monitoramento e alertas
- Tratamento robusto de falhas
- Processamento de arquivos em lote
- Validação em múltiplas camadas

Este projeto serve como base sólida para sistemas reais de e-commerce, gestão de pedidos ou qualquer aplicação que precise processar dados de forma assíncrona e escalável.