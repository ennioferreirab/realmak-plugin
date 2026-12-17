# Modelo de pedido de esclarecimento

Usado a partir da análise do edital (`impugnacao[]`, `perguntas_tecnico[]` e sinais de direcionamento) quando a analista pedir o texto. **Só é enviado após aprovação humana**, pelo canal e dentro do prazo do edital (em geral, até 3 dias úteis antes da sessão).

---

**Para:** <canal do edital (e-mail ou campo do sistema)>
**Assunto:** Pedido de esclarecimento — <modalidade e número> — <órgão>

Prezado(a) Pregoeiro(a),

A <empresa> (CNPJ <cnpj>), interessada no <modalidade e número>, solicita esclarecimento sobre o item <número do item do edital/TR/caderno>, que exige:

> "<trecho literal>"

**Pergunta:** <pergunta objetiva e fechada, ex.: "Será aceito atestado de instalação de sistema de controle centralizado de VRF de outro fabricante, com funcionalidades equivalentes?">

**Fundamento:** <motivo curto, ex.: a exigência de marca e modelo específicos no atestado pode restringir a competição, nos termos da Lei 14.133/2021; equivalência técnica comprovável por <documento>.>

Agradecemos a atenção.

<nome> — <cargo>
<empresa> · <telefone> · <e-mail>

---

**Notas para quem aprova:**
- Prazo-limite: <data>.
- Se a resposta for negativa e a exigência parecer restritiva, avaliar impugnação (pedido de alteração do edital).

---

## Variante: o edital se contradiz (divergência entre dois trechos)

Para `edital.json.divergencias[].pergunta_orgao`. Só vale com o prazo de esclarecimento **ainda aberto**; com o prazo encerrado não se escreve a pergunta, e o fato fica em `motivo_da_escolha`.

> A <empresa> (CNPJ <cnpj>), interessada no <modalidade e número>, identificou duas disposições que se contradizem sobre <tema, ex.: o prazo de atendimento de emergência>:
>
> - **Trecho A** (<documento e item>): "<trecho literal>".
> - **Trecho B** (<documento e item>): "<trecho literal>".
>
> **Pergunta:** Qual das duas disposições vale para a execução do contrato e para a formação do preço: a do trecho A ou a do trecho B?
>
> **Fundamento:** <o que muda no preço ou na execução, sem número interno; ex.: a primeira exige equipe na cidade, a segunda não>. Pedimos a indicação da base vinculante (item do edital que fixe a precedência entre os documentos).

Notas para quem aprova: dizer, na própria divergência, qual leitura a conta adota até a resposta e quanto custa a outra (`custo_mes`).
