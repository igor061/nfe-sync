-- Schema das NF-e recebidas via distribuicao DFe (nfe-sync). Idempotente.
create schema if not exists nfe;

create table if not exists nfe.documentos (
    cnpj_interessado  char(14)    not null,
    chave             char(44)    not null,
    tipo              text        not null check (tipo in ('completa', 'resumo')),
    emitente_cnpj     text,
    emitente_nome     text,
    destinatario_cnpj text,
    numero            bigint,
    serie             int,
    emitida_em        timestamptz,
    valor_total       numeric(15, 2),
    cstat             text,
    protocolo         text,
    arquivo           text        not null,
    xml               text        not null,
    atualizado_em     timestamptz not null default now(),
    primary key (cnpj_interessado, chave)
);

create table if not exists nfe.eventos (
    cnpj_interessado char(14)    not null,
    arquivo          text        not null,
    chave            char(44)    not null,
    tp_evento        text,
    seq              int,
    descricao        text,
    ocorrido_em      timestamptz,
    cstat            text,
    xml              text        not null,
    atualizado_em    timestamptz not null default now(),
    primary key (cnpj_interessado, arquivo)
);
create index if not exists eventos_chave_idx on nfe.eventos (chave);

-- Pedidos de ciencia da operacao feitos pela UI (ranchoapp). O servico processa os
-- 'pendente' da sua empresa no inicio de cada rodada; o XML completo chega depois
-- pela distribuicao DFe normal. Nada e manifestado sem um pedido explicito.
create table if not exists nfe.pedidos_ciencia (
    cnpj_interessado char(14)    not null,
    chave            char(44)    not null,
    solicitado_por   text        not null,
    solicitado_em    timestamptz not null default now(),
    status           text        not null default 'pendente'
                     check (status in ('pendente', 'feito', 'erro')),
    cstat            text,
    mensagem         text,
    processado_em    timestamptz,
    primary key (cnpj_interessado, chave)
);

-- Limite da busca do XML pela chave depois da ciencia (evita martelar a SEFAZ) e formato.
alter table nfe.pedidos_ciencia add column if not exists buscas int not null default 0;
alter table nfe.pedidos_ciencia add column if not exists ultima_busca_em timestamptz;
do $$ begin
    alter table nfe.pedidos_ciencia add constraint pedidos_ciencia_chave_fmt check (chave ~ '^[0-9]{44}$');
exception when duplicate_object then null; end $$;
do $$ begin
    alter table nfe.pedidos_ciencia add constraint pedidos_ciencia_cnpj_fmt check (cnpj_interessado ~ '^[0-9]{14}$');
exception when duplicate_object then null; end $$;

-- Tipo do evento pedido: 'ciencia' (prazo de 10 dias da emissao) ou 'confirmacao' (Confirmacao da Operacao,
-- 180 dias; o app pede quando a loja informa o numero da NF na entrada = mercadoria recebida).
alter table nfe.pedidos_ciencia add column if not exists tipo text not null default 'ciencia';
do $$ begin
    alter table nfe.pedidos_ciencia add constraint pedidos_ciencia_tipo_ck check (tipo in ('ciencia', 'confirmacao'));
exception when duplicate_object then null; end $$;

-- Gatilho: pedido pendente novo (ou reaberto) avisa o servico na hora (LISTEN nfe_pedidos_ciencia).
create or replace function nfe.avisar_pedido_ciencia() returns trigger language plpgsql as $$
begin
    perform pg_notify('nfe_pedidos_ciencia', new.cnpj_interessado);
    return new;
end $$;
drop trigger if exists avisar_pedido_ciencia on nfe.pedidos_ciencia;
create trigger avisar_pedido_ciencia after insert or update of status on nfe.pedidos_ciencia
    for each row when (new.status = 'pendente') execute function nfe.avisar_pedido_ciencia();

-- Pedagio: ultimo estado da consulta por NSU de cada empresa (uma linha por CNPJ), gravado pela rodada.
-- bloqueado_ate = fim do cooldown (137: 61 min, 656: 240 min); consultado_em/cstat/motivo = ultima consulta real.
create table if not exists nfe.consultas_status (
    cnpj_interessado char(14)    primary key check (cnpj_interessado ~ '^[0-9]{14}$'),
    empresa          text        not null,
    rodada_em        timestamptz not null,
    consultado_em    timestamptz,
    cstat            text,
    motivo           text,
    ult_nsu          bigint,
    max_nsu          bigint,
    bloqueado_ate    timestamptz,
    ultimo_656_em    timestamptz
);

-- Pedidos de consulta (botao da UI): o gatilho roda a rodada normal da empresa; forcar = ignora o cooldown.
create table if not exists nfe.pedidos_consulta (
    id               bigserial   primary key,
    cnpj_interessado char(14)    not null check (cnpj_interessado ~ '^[0-9]{14}$'),
    solicitado_por   text        not null,
    solicitado_em    timestamptz not null default now(),
    forcar           boolean     not null default false,
    status           text        not null default 'pendente' check (status in ('pendente', 'feito', 'erro')),
    cstat            text,
    mensagem         text,
    processado_em    timestamptz
);
create unique index if not exists pedidos_consulta_pendente_uq on nfe.pedidos_consulta (cnpj_interessado)
    where status = 'pendente';

create or replace function nfe.avisar_pedido_consulta() returns trigger language plpgsql as $$
begin
    perform pg_notify('nfe_pedidos_consulta', new.cnpj_interessado);
    return new;
end $$;
drop trigger if exists avisar_pedido_consulta on nfe.pedidos_consulta;
create trigger avisar_pedido_consulta after insert or update of status on nfe.pedidos_consulta
    for each row when (new.status = 'pendente') execute function nfe.avisar_pedido_consulta();
