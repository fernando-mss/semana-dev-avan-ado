// Substitua pelos seus endpoints reais
const API_GATEWAY_URL = 'https://SEU_ENDPOINT.execute-api.us-east-1.amazonaws.com/dev/pedidos';
const PRESIGNED_URL_ENDPOINT = 'https://SEU_ENDPOINT.execute-api.us-east-1.amazonaws.com/dev/presigned-url';
const DYNAMODB_API = 'https://SEU_ENDPOINT.execute-api.us-east-1.amazonaws.com/dev/consultar-pedidos';
const OPERACOES_API = 'https://SEU_ENDPOINT.execute-api.us-east-1.amazonaws.com/dev/operacoes';

// Função para enviar pedido
document.getElementById('pedidoForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const pedido = {
    pedidoId: document.getElementById('pedidoId').value,
    clienteId: document.getElementById('clienteId').value,
    itens: [{
      produto: document.getElementById('produto').value,
      quantidade: parseInt(document.getElementById('quantidade').value)
    }]
  };

  try {
    const res = await fetch(API_GATEWAY_URL, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify(pedido)
    });

    const status = document.getElementById('pedidoStatus');
    if (res.ok) {
      const response = await res.json();
      status.innerHTML = '<div class="alert alert-success">Pedido enviado com sucesso!</div>';
      document.getElementById('pedidoForm').reset();
    } else {
      const errorText = await res.text();
      status.innerHTML = `<div class="alert alert-danger">Erro ao enviar pedido: ${errorText}</div>`;
    }
  } catch (error) {
    const status = document.getElementById('pedidoStatus');
    status.innerHTML = `<div class="alert alert-danger">Erro de rede: ${error.message}</div>`;
  }
});

// Função para alterar pedido
document.getElementById('alterarPedidoBtn').addEventListener('click', async () => {
  const pedidoId = document.getElementById('alterarPedidoId').value;
  const novoProduto = document.getElementById('novoProduto').value;
  const novaQuantidade = document.getElementById('novaQuantidade').value;

  if (!pedidoId || !novoProduto || !novaQuantidade) {
    alert('Preencha todos os campos para alterar o pedido');
    return;
  }

  const alteracao = {
    operacao: 'alterar',
    pedidoId: pedidoId,
    novosItens: [{
      produto: novoProduto,
      quantidade: parseInt(novaQuantidade)
    }]
  };

  try {
    const res = await fetch(OPERACOES_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify(alteracao)
    });

    const status = document.getElementById('operacaoStatus');
    if (res.ok) {
      status.innerHTML = '<div class="alert alert-success">Solicitação de alteração enviada com sucesso!</div>';
      document.getElementById('alterarPedidoId').value = '';
      document.getElementById('novoProduto').value = '';
      document.getElementById('novaQuantidade').value = '';
    } else {
      const errorText = await res.text();
      status.innerHTML = `<div class="alert alert-danger">Erro ao alterar pedido: ${errorText}</div>`;
    }
  } catch (error) {
    const status = document.getElementById('operacaoStatus');
    status.innerHTML = `<div class="alert alert-danger">Erro de rede: ${error.message}</div>`;
  }
});

// Função para cancelar pedido
document.getElementById('cancelarPedidoBtn').addEventListener('click', async () => {
  const pedidoId = document.getElementById('cancelarPedidoId').value;

  if (!pedidoId) {
    alert('Informe o ID do pedido para cancelar');
    return;
  }

  const cancelamento = {
    operacao: 'cancelar',
    pedidoId: pedidoId
  };

  try {
    const res = await fetch(OPERACOES_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify(cancelamento)
    });

    const status = document.getElementById('operacaoStatus');
    if (res.ok) {
      status.innerHTML = '<div class="alert alert-success">Solicitação de cancelamento enviada com sucesso!</div>';
      document.getElementById('cancelarPedidoId').value = '';
    } else {
      const errorText = await res.text();
      status.innerHTML = `<div class="alert alert-danger">Erro ao cancelar pedido: ${errorText}</div>`;
    }
  } catch (error) {
    const status = document.getElementById('operacaoStatus');
    status.innerHTML = `<div class="alert alert-danger">Erro de rede: ${error.message}</div>`;
  }
});

// Função para upload de arquivo
document.getElementById('uploadBtn').addEventListener('click', async () => {
  const fileInput = document.getElementById('arquivoInput');
  const file = fileInput.files[0];
  if (!file) return alert('Selecione um arquivo JSON');

  try {
    const presignedRes = await fetch(PRESIGNED_URL_ENDPOINT, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify({ filename: file.name })
    });

    if (!presignedRes.ok) {
      throw new Error('Erro ao obter URL pré-assinada');
    }

    const { url } = await presignedRes.json();
    const uploadRes = await fetch(url, {
      method: 'PUT',
      body: file
    });

    const status = document.getElementById('uploadStatus');
    if (uploadRes.ok) {
      status.innerHTML = '<div class="alert alert-success">Arquivo enviado para o S3 com sucesso!</div>';
      fileInput.value = '';
    } else {
      status.innerHTML = '<div class="alert alert-danger">Erro ao enviar arquivo para o S3.</div>';
    }
  } catch (error) {
    const status = document.getElementById('uploadStatus');
    status.innerHTML = `<div class="alert alert-danger">Erro: ${error.message}</div>`;
  }
});

// Função para carregar pedidos
document.getElementById('carregarPedidosBtn').addEventListener('click', async () => {
  try {
    const res = await fetch(DYNAMODB_API, {
      method: 'GET',
      headers: {
        'Accept': 'application/json'
      }
    });

    if (!res.ok) {
      throw new Error('Erro ao buscar pedidos');
    }

    const pedidos = await res.json();
    const lista = document.getElementById('listaPedidos');
    lista.innerHTML = '';
    
    if (!pedidos || pedidos.length === 0) {
      lista.innerHTML = '<li class="list-group-item bg-dark text-light">Nenhum pedido encontrado</li>';
      return;
    }

    pedidos.forEach(p => {
      const li = document.createElement('li');
      li.className = 'list-group-item bg-dark text-light';
      li.innerHTML = `
        <strong>ID:</strong> ${p.pedidoId || 'N/A'} - 
        <strong>Status:</strong> ${p.statusPedido || 'N/A'} - 
        <strong>Cliente:</strong> ${p.clienteId || 'N/A'}
        ${p.timestamp ? `<br><small>Data: ${new Date(p.timestamp).toLocaleString('pt-BR')}</small>` : ''}
      `;
      lista.appendChild(li);
    });
  } catch (error) {
    const lista = document.getElementById('listaPedidos');
    lista.innerHTML = `<li class="list-group-item bg-danger text-light">Erro ao carregar pedidos: ${error.message}</li>`;
  }
});