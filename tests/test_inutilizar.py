import pytest
from unittest.mock import patch, MagicMock
from nfe_sync.inutilizacao import inutilizar
from nfe_sync.exceptions import NfeValidationError
from nfe_sync.results import ResultadoInutilizacao


JUSTIFICATIVA_VALIDA = "Numero pulado por erro de sistema"


class TestInutilizarValidacao:
    def test_justificativa_curta(self, empresa_sul):
        with pytest.raises(NfeValidationError, match="15 caracteres"):
            inutilizar(empresa_sul, "1", 10, 10, "curta")

    def test_numero_inicial_maior_que_final(self, empresa_sul):
        with pytest.raises(NfeValidationError, match="menor ou igual"):
            inutilizar(empresa_sul, "1", 10, 5, JUSTIFICATIVA_VALIDA)


class TestInutilizarSefaz:
    def test_chama_sefaz_com_retry(self, empresa_sul):
        xml_bytes = (
            b'<?xml version="1.0"?>'
            b'<retInutNFe xmlns="http://www.portalfiscal.inf.br/nfe">'
            b'<infInut><cStat>102</cStat><xMotivo>Inutilizacao de numero homologado</xMotivo>'
            b'<nProt>135240000012345</nProt></infInut>'
            b'</retInutNFe>'
        )
        mock_resp = MagicMock()
        mock_resp.content = xml_bytes

        with patch("nfe_sync.inutilizacao.chamar_sefaz") as mock_chamar:
            from pynfe.utils import etree
            xml_el = etree.fromstring(xml_bytes)
            mock_chamar.return_value = (xml_el, xml_bytes.decode())
            resultado = inutilizar(empresa_sul, "1", 10, 10, JUSTIFICATIVA_VALIDA)

        mock_chamar.assert_called_once_with(
            empresa_sul, "inutilizacao",
            modelo="nfe", cnpj=empresa_sul.emitente.cnpj,
            numero_inicial=10, numero_final=10,
            justificativa=JUSTIFICATIVA_VALIDA, serie="1",
        )
        assert isinstance(resultado, ResultadoInutilizacao)


class TestInutilizarModelo:
    def _xml(self):
        from pynfe.utils import etree
        b = (b'<retInutNFe xmlns="http://www.portalfiscal.inf.br/nfe"><infInut><cStat>102</cStat>'
             b'<xMotivo>Inutilizacao de numero homologado</xMotivo><nProt>153260000000001</nProt></infInut></retInutNFe>')
        return etree.fromstring(b), b.decode()

    def test_nfce_passa_modelo_65(self, empresa_sul):
        with patch("nfe_sync.inutilizacao.chamar_sefaz", return_value=self._xml()) as mock_chamar:
            resultado = inutilizar(empresa_sul, "5", 2513, 2513, JUSTIFICATIVA_VALIDA, modelo="nfce")
        assert mock_chamar.call_args.kwargs["modelo"] == "nfce"
        assert mock_chamar.call_args.kwargs["serie"] == "5"
        assert resultado.sucesso and resultado.protocolo == "153260000000001"

    def test_padrao_continua_nfe(self, empresa_sul):
        with patch("nfe_sync.inutilizacao.chamar_sefaz", return_value=self._xml()) as mock_chamar:
            inutilizar(empresa_sul, "1", 10, 10, JUSTIFICATIVA_VALIDA)
        assert mock_chamar.call_args.kwargs["modelo"] == "nfe"

    def test_modelo_invalido(self, empresa_sul):
        with pytest.raises(NfeValidationError, match="modelo"):
            inutilizar(empresa_sul, "1", 10, 10, JUSTIFICATIVA_VALIDA, modelo="57")


def test_cli_aceita_modelo_nfce():
    import argparse
    from nfe_sync.commands.inutilizacao import InutilizacaoBlueprint
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    InutilizacaoBlueprint().register(sub, parser)
    args = parser.parse_args(["inutilizar", "X", "--serie", "5", "--inicio", "1", "--fim", "1",
                              "--justificativa", JUSTIFICATIVA_VALIDA, "--modelo", "nfce"])
    assert args.modelo == "nfce"
    args = parser.parse_args(["inutilizar", "X", "--serie", "5", "--inicio", "1", "--fim", "1",
                              "--justificativa", JUSTIFICATIVA_VALIDA])
    assert args.modelo == "nfe"
