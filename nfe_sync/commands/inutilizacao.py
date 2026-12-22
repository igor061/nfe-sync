import argparse
import os
import sys

from . import CliBlueprint, _carregar, _salvar_log_xml

# Texto padrao definido pelo Igor (TK-801) para inutilizar NFC-e que caiu em contingencia.
JUSTIFICATIVA_PADRAO_NFCE = "Falha no envio da NFC-e, outra numeracao foi utilizada"


def cmd_inutilizar(args):
    empresa, estado = _carregar(args)
    cnpj = empresa.emitente.cnpj

    print(f"Empresa: {empresa.nome} (CNPJ {cnpj})")
    print(f"Ambiente: {'Homologacao' if empresa.homologacao else 'Producao'}")
    modelo = getattr(args, "modelo", "nfe")
    if not args.justificativa:
        if modelo != "nfce":
            print("Erro: --justificativa e obrigatoria para NF-e (55).", file=sys.stderr)
            sys.exit(2)
        args.justificativa = JUSTIFICATIVA_PADRAO_NFCE
    print(f"Modelo: {'NFC-e (65)' if modelo == 'nfce' else 'NF-e (55)'}")
    print(f"Serie: {args.serie}")
    print(f"Faixa: {args.inicio} a {args.fim}")
    print(f"Justificativa: {args.justificativa}")
    print()

    from ..inutilizacao import inutilizar
    resultado = inutilizar(empresa, args.serie, args.inicio, args.fim, args.justificativa, modelo=modelo)

    _salvar_log_xml(resultado.xml_resposta, "inutilizacao", f"{cnpj}-{modelo}-serie{args.serie}-{args.inicio}-{args.fim}")
    os.makedirs("xml/inutilizacao", exist_ok=True)
    arquivo = f"xml/inutilizacao/inut-{modelo}-serie{args.serie}-{args.inicio}-{args.fim}.xml"
    with open(arquivo, "w") as f:
        f.write(resultado.xml)

    print("=== RESULTADO ===")
    for r in resultado.resultados:
        print(f"  cStat={r['status']}  {r['motivo']}")
    if resultado.protocolo:
        print(f"  Protocolo: {resultado.protocolo}")
    print(f"  Resposta salva em: {arquivo}")

    if not resultado.sucesso:
        sys.exit(1)


class InutilizacaoBlueprint(CliBlueprint):
    def register(self, subparsers, parser, amb_parent=None) -> None:
        parents = [amb_parent] if amb_parent else []
        p = subparsers.add_parser(
            "inutilizar",
            parents=parents,
            help=argparse.SUPPRESS,
            description="Inutiliza uma faixa de numeros de NF-e (55) ou NFC-e (65) na SEFAZ.",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="Exemplo:\n  nfe-sync inutilizar MINHAEMPRESA --serie 1 --inicio 5 --fim 8 --justificativa 'Numeracao nao utilizada'",
        )
        p.add_argument("empresa", help="Nome da empresa (secao no nfe-sync.conf.ini)")
        p.add_argument("--serie", required=True, help="Serie da nota")
        p.add_argument("--modelo", choices=["nfe", "nfce"], default="nfe", help="nfe (55, padrao) ou nfce (65)")
        p.add_argument("--inicio", required=True, type=int, help="Numero inicial da faixa")
        p.add_argument("--fim", required=True, type=int, help="Numero final da faixa")
        p.add_argument(
            "--justificativa",
            help=f"Justificativa (minimo 15 caracteres). Obrigatoria em NF-e; em NFC-e o padrao e '{JUSTIFICATIVA_PADRAO_NFCE}'",
        )
        p.set_defaults(func=cmd_inutilizar)
