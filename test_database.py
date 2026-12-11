from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd


class _FakeQueryBuilder:
    def __init__(self, paginas):
        self._paginas = paginas
        self.chamadas_order = []
        self.chamadas_range = []
        self._inicio = 0
        self._fim = 999

    def select(self, query):
        return self

    def order(self, coluna, desc=False):
        self.chamadas_order.append((coluna, desc))
        return self

    def range(self, inicio, fim):
        self.chamadas_range.append((inicio, fim))
        self._inicio = inicio
        self._fim = fim
        return self

    def execute(self):
        dados = self._paginas.get((self._inicio, self._fim), [])
        return SimpleNamespace(data=dados)


def _item_transacao(idx, data_str):
    return {
        "id": idx,
        "data": data_str,
        "descricao": f"Lancamento {idx}",
        "valor": 100.0,
        "recorrente": False,
        "tipo": "Receita",
        "categorias": {"nome": "Dízimos"},
        "subcategorias": {"nome": "Geral"},
    }


def _importar_database_com_mock(paginas):
    fake_builder = _FakeQueryBuilder(paginas)
    fake_conn = MagicMock()
    fake_conn.table.return_value = fake_builder

    with patch("streamlit.connection", return_value=fake_conn):
        import importlib
        import utils.database as db

        db = importlib.reload(db)
        db.conn = fake_conn
        db.carregar_transacoes.clear()
        return db, fake_builder


def test_carregar_transacoes_pagina_alem_de_mil_registros():
    """Garante que registros antigos (jan/fev 2025) após a 1000ª linha sejam carregados."""
    pagina_1 = [_item_transacao(2000 - i, "2026-06-01") for i in range(1000)]
    pagina_2 = [
        _item_transacao(2, "2025-02-15"),
        _item_transacao(1, "2025-01-10"),
    ]
    db, builder = _importar_database_com_mock({(0, 999): pagina_1, (1000, 1999): pagina_2})

    df = db.carregar_transacoes()

    assert len(df) == 1002
    assert pd.Timestamp("2025-01-10") in df.index
    assert pd.Timestamp("2025-02-15") in df.index
    assert builder.chamadas_range == [(0, 999), (1000, 1999)]
    assert builder.chamadas_order[:2] == [("data", True), ("id", True)]


def test_carregar_transacoes_multiplo_exato_do_tamanho_de_pagina():
    """Para quando a página seguinte vier vazia após uma página cheia."""
    pagina_1 = [_item_transacao(1000 - i, "2025-03-01") for i in range(1000)]
    db, builder = _importar_database_com_mock({(0, 999): pagina_1, (1000, 1999): []})

    df = db.carregar_transacoes()

    assert len(df) == 1000
    assert builder.chamadas_range == [(0, 999), (1000, 1999)]


def test_carregar_transacoes_vazio():
    """Retorna DataFrame vazio quando não há transações no banco."""
    db, builder = _importar_database_com_mock({(0, 999): []})

    df = db.carregar_transacoes()

    assert df.empty
    assert builder.chamadas_range == [(0, 999)]
