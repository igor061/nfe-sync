"""Testes para commands/inutilizacao.py — Issue #41."""
import pytest
from unittest.mock import patch, MagicMock

from nfe_sync.results import ResultadoInutilizacao


def _make_resultado(sucesso, c_stat, motivo):
    return ResultadoInutilizacao(
        sucesso=sucesso,
        resultados=[{"status": c_stat, "motivo": motivo}],
        protocolo="123456789" if sucesso else None,
        xml="<inutNFe/>",
        xml_resposta="<retInutNFe/>",
    )


def _make_args(empresa):
    args = MagicMock()
    args.empresa = empresa.nome
    args.serie = "1"
    args.inicio = 900000
    args.fim = 900000
    args.justificativa = "Numeracao nao utilizada no sistema"
    args.homologacao = True
    args.producao = False
    return args


class TestCmdInutilizarExitCode:
    """Issue #41: exit code 1 quando SEFAZ rejeita inutilizacao."""

    def test_exit_0_quando_sucesso(self, empresa_sul, tmp_path, capsys):
        from nfe_sync.commands.inutilizacao import cmd_inutilizar

        resultado = _make_resultado(True, "102", "Inutilizacao de numero homologado")
        args = _make_args(empresa_sul)

        with patch("nfe_sync.commands.inutilizacao._carregar", return_value=(empresa_sul, {})), \
             patch("nfe_sync.inutilizacao.inutilizar", return_value=resultado), \
             patch("nfe_sync.commands.inutilizacao._salvar_log_xml"), \
             patch("nfe_sync.commands.inutilizacao.os.makedirs"), \
             patch("builtins.open", MagicMock()):
            cmd_inutilizar(args)  # não deve levantar SystemExit

    def test_exit_1_quando_rejeicao(self, empresa_sul, capsys):
        from nfe_sync.commands.inutilizacao import cmd_inutilizar

        resultado = _make_resultado(False, "266", "Rejeicao: Serie utilizada nao permitida no Web Service")
        args = _make_args(empresa_sul)

        with patch("nfe_sync.commands.inutilizacao._carregar", return_value=(empresa_sul, {})), \
             patch("nfe_sync.inutilizacao.inutilizar", return_value=resultado), \
             patch("nfe_sync.commands.inutilizacao._salvar_log_xml"), \
             patch("nfe_sync.commands.inutilizacao.os.makedirs"), \
             patch("builtins.open", MagicMock()):
            with pytest.raises(SystemExit) as exc:
                cmd_inutilizar(args)

        assert exc.value.code == 1

    def test_resultado_impresso_antes_exit(self, empresa_sul, capsys):
        """Mesmo em caso de erro, o cStat é impresso antes do exit."""
        from nfe_sync.commands.inutilizacao import cmd_inutilizar

        resultado = _make_resultado(False, "266", "Rejeicao: Serie utilizada nao permitida")
        args = _make_args(empresa_sul)

        with patch("nfe_sync.commands.inutilizacao._carregar", return_value=(empresa_sul, {})), \
             patch("nfe_sync.inutilizacao.inutilizar", return_value=resultado), \
             patch("nfe_sync.commands.inutilizacao._salvar_log_xml"), \
             patch("nfe_sync.commands.inutilizacao.os.makedirs"), \
             patch("builtins.open", MagicMock()):
            with pytest.raises(SystemExit):
                cmd_inutilizar(args)

        out = capsys.readouterr().out
        assert "266" in out
        assert "RESULTADO" in out


class TestJustificativaPadraoNfce:
    """TK-801: NFC-e sem --justificativa usa o texto padrao; NF-e continua exigindo."""

    def _rodar(self, empresa, args):
        from nfe_sync.commands.inutilizacao import cmd_inutilizar
        resultado = _make_resultado(True, "102", "Inutilizacao de numero homologado")
        with patch("nfe_sync.commands.inutilizacao._carregar", return_value=(empresa, {})), \
             patch("nfe_sync.inutilizacao.inutilizar", return_value=resultado) as inut, \
             patch("nfe_sync.commands.inutilizacao._salvar_log_xml"), \
             patch("nfe_sync.commands.inutilizacao.os.makedirs"), \
             patch("builtins.open", MagicMock()):
            cmd_inutilizar(args)
        return inut

    def test_nfce_sem_justificativa_usa_padrao(self, empresa_sul):
        from nfe_sync.commands.inutilizacao import JUSTIFICATIVA_PADRAO_NFCE
        args = _make_args(empresa_sul)
        args.justificativa = None
        args.modelo = "nfce"
        inut = self._rodar(empresa_sul, args)
        assert inut.call_args.args[4] == JUSTIFICATIVA_PADRAO_NFCE
        assert JUSTIFICATIVA_PADRAO_NFCE == "Falha no envio da NFC-e, outra numeracao foi utilizada"

    def test_nfce_com_justificativa_mantem_a_informada(self, empresa_sul):
        args = _make_args(empresa_sul)
        args.modelo = "nfce"
        inut = self._rodar(empresa_sul, args)
        assert inut.call_args.args[4] == "Numeracao nao utilizada no sistema"

    def test_nfe_sem_justificativa_recusa(self, empresa_sul):
        from nfe_sync.commands.inutilizacao import cmd_inutilizar
        args = _make_args(empresa_sul)
        args.justificativa = None
        args.modelo = "nfe"
        with patch("nfe_sync.commands.inutilizacao._carregar", return_value=(empresa_sul, {})), \
             patch("nfe_sync.inutilizacao.inutilizar") as inut:
            with pytest.raises(SystemExit) as exc:
                cmd_inutilizar(args)
        assert exc.value.code == 2
        inut.assert_not_called()
