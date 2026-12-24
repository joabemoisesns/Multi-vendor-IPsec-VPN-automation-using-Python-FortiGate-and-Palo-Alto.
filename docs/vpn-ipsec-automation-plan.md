# Automação de VPN IPsec Site-to-Site — FortiGate e Palo Alto

## 1. Objetivo

Este projeto demonstra o planejamento e o desenvolvimento de uma automação para provisionamento de VPN IPsec Site-to-Site entre equipamentos de fabricantes diferentes: Fortinet FortiGate e Palo Alto Networks.

A solução utiliza Python e as APIs dos fabricantes (REST API no FortiGate e XML API no Palo Alto) para gerar e executar operações de configuração de Phase 1, Phase 2, rotas estáticas e políticas de firewall.

O provisionamento possui modo de simulação (dry-run) como comportamento padrão e exige confirmação explícita para executar alterações nos equipamentos.

O projeto também documenta procedimentos de pré-validação, segurança, compatibilidade criptográfica, testes operacionais, backup e rollback como etapas de evolução da solução.

**Importante:** as funcionalidades descritas como planejamento ou evolução não devem ser interpretadas como recursos já implementados no código atual.

## 2. Definição dos parâmetros da VPN

### 2.1. Topologia e endereçamento

A topologia foi desenvolvida em laboratório virtual utilizando FortiGate e Palo Alto.

| Parâmetro | FortiGate | Palo Alto |
|---|---|---|
| Equipamento | FGT01-LAB | PA-VM |
| Fabricante | Fortinet | Palo Alto Networks |
| IP WAN local | 198.51.100.2 | 203.0.113.2 |
| IP do peer remoto | 203.0.113.2 | 198.51.100.2 |
| Interface WAN | port2 | ethernet1/1 |
| Interface LAN | port3 | ethernet1/3 |
| Rede LAN protegida | 10.20.10.0/24 | 10.10.200.0/24 |
| Interface de túnel | FGT-PA-IKE2 | tunnel.1 |
| IP da interface de túnel | 169.255.1.1/30 | 169.255.1.2/30 |

Rede de trânsito do túnel: 169.255.1.0/30.

Endereços utilizados para acesso às APIs:

- FortiGate: https://198.51.100.2/api/v2/
- Palo Alto: https://10.20.200.2/api/

Os endereços de gerenciamento utilizados pelas APIs não devem ser confundidos com os endereços WAN dos peers IPsec ou com as redes LAN protegidas.

Os endereços apresentados pertencem ao ambiente de laboratório e são utilizados como referência para a implementação.

### 2.2. Identificação dos objetos existentes no laboratório

FortiGate:

- Phase 1: FGT-PA-IKE2
- Phase 2: FGT-PA-IKE2-P2
- Interface de túnel: FGT-PA-IKE2

Palo Alto:

- IKE Gateway: PALO-FORTE
- IPsec Tunnel: PALO-FORTEGATE
- Interface de túnel: tunnel.1
- Virtual Router: VIRTUAL-TESTE
- Zona WAN: OUTSIDE
- Zona LAN: INSIDE
- Zona VPN: VPN-IPSEC

Os nomes acima identificam os objetos observados no laboratório. O código de provisionamento utiliza o nome definido no arquivo de especificação e não realiza automaticamente o reaproveitamento de todos os objetos existentes.

### 2.3. Parâmetros de Phase 1

Parâmetros observados na VPN funcional do laboratório:

| Parâmetro | Valor |
|---|---|
| IKE Version | IKEv2 |
| Authentication | Pre-Shared Key (PSK) |
| PSK | Variável de ambiente IPSEC_PSK |
| Diffie-Hellman Group | 14 |
| Encryption | DES |
| Authentication Algorithm | SHA1 |
| Lifetime | 86400 segundos |

A chave pré-compartilhada deve ser armazenada em variável de ambiente, nunca diretamente no código-fonte ou no repositório Git.

### 2.4. Parâmetros de Phase 2

| Parâmetro | Valor |
|---|---|
| Protocol | ESP |
| Encryption | DES |
| Authentication | SHA1 |
| PFS | Habilitado |
| PFS Group | 14 |
| Lifetime | 43200 segundos |

DES e SHA1 são utilizados exclusivamente como referência de compatibilidade do laboratório. São algoritmos legados e não devem ser utilizados em novas implementações de produção.

Para ambientes de produção, devem ser avaliadas propostas modernas, como AES-256-GCM ou AES-256-CBC com SHA-256, respeitando a compatibilidade entre os fabricantes.

AES-GCM já oferece autenticação e integridade, não sendo necessário combiná-lo com SHA-256 como algoritmo de autenticação separado.

**Atenção à especificação:** o arquivo config/vpn_spec.example.json deve utilizar propostas compatíveis com o ambiente que será provisionado. A versão atual do exemplo contém AES256/SHA256, enquanto a VPN observada no laboratório utiliza DES/SHA1. Essa diferença precisa ser resolvida antes de qualquer execução com --apply.

### 2.5. Proxy IDs e Traffic Selectors

Os seletores de tráfego devem representar as mesmas redes nos dois equipamentos, respeitando a direção local/remota de cada fabricante.

FortiGate:

- Local subnet: 10.20.10.0/24
- Remote subnet: 10.10.200.0/24

Palo Alto:

- Local subnet: 10.10.200.0/24
- Remote subnet: 10.20.10.0/24

A compatibilidade dos seletores é necessária para a negociação correta da Phase 2.

O código atual constrói os seletores da Phase 2 no FortiGate utilizando o primeiro prefixo de cada lista. No Palo Alto, a implementação atual não cria explicitamente objetos Proxy ID. Essa funcionalidade permanece como melhoria futura.

## 3. Ferramentas e APIs utilizadas

### 3.1. FortiGate — REST API

A automação utiliza a REST API do FortiOS, com autenticação por token.

Endpoint base:

https://198.51.100.2/api/v2/

Recursos utilizados pelo cliente FortiGate:

- Phase 1: /api/v2/cmdb/vpn.ipsec/phase1-interface
- Phase 2: /api/v2/cmdb/vpn.ipsec/phase2-interface
- Rotas estáticas: /api/v2/cmdb/router/static
- Políticas de firewall: /api/v2/cmdb/firewall/policy

O código utiliza requisições HTTP POST para criação dos objetos.

Existe uma rotina de tentativa de atualização (upsert_json), utilizada atualmente para a Phase 1. Essa rotina tenta POST e, em caso de erro HTTP, tenta PUT no caminho do objeto.

A Phase 2, as políticas e as rotas são enviadas diretamente por POST na implementação atual.

Portanto, a idempotência completa e a consulta prévia de todos os objetos ainda não estão implementadas.

### 3.2. Palo Alto Networks — XML API

A automação utiliza a XML API do PAN-OS.

Endpoint base:

https://10.20.200.2/api/

A autenticação é realizada por API Key.

As operações construídas pelo cliente Palo Alto incluem:

- Configuração do IKE Gateway.
- Configuração do IPsec Tunnel.
- Configuração de rotas estáticas.
- Commit das alterações.
- Consulta do resultado de jobs de commit.

A implementação utiliza os perfis criptográficos existentes no equipamento, identificados no código como Phase-1 e Phase-2.

A interface WAN ethernet1/1 também está definida diretamente no código atual.

O código não cria automaticamente os perfis criptográficos, as zonas, as Security Policies, os Proxy IDs ou todas as associações necessárias para uma implantação independente.

No Palo Alto, as alterações realizadas pela API são inicialmente aplicadas à configuração candidata (candidate configuration). É necessário executar commit para efetivar as alterações.

O commit é opcional na implementação atual e depende do parâmetro --commit-pa.

### 3.3. Linguagem e bibliotecas

A implementação utiliza Python.

Bibliotecas utilizadas atualmente:

- argparse: argumentos de execução.
- json: leitura e manipulação de especificações e payloads.
- os: leitura de variáveis de ambiente.
- sys: códigos de saída e mensagens de erro.
- ssl: contexto de conexão HTTPS.
- urllib: comunicação HTTP/HTTPS com as APIs.
- xml.etree.ElementTree: interpretação de respostas XML do Palo Alto.
- time: controle de espera e consulta de jobs.

As bibliotecas utilizadas são, em sua maioria, da biblioteca padrão do Python.

O código não utiliza atualmente requests, Paramiko ou Netmiko.

### 3.4. Estrutura atual do projeto

```text
vpn-ipsec-automation/
├── clients/
│   ├── __init__.py
│   ├── fortigate.py
│   └── paloalto.py
├── config/
│   └── vpn_spec.example.json
├── docs/
│   └── vpn-ipsec-automation-plan.md
├── provision_ipsec.py
├── .gitignore
```

O arquivo .env é utilizado localmente para armazenar credenciais e não deve ser versionado.

O arquivo de especificação de exemplo deve conter somente parâmetros fictícios ou não sensíveis.

## 4. Etapas do processo de automação

### 4.1. Preparação e credenciais

Antes da execução, são necessárias as seguintes variáveis de ambiente:

- FGT_API_TOKEN
- PA_API_KEY
- IPSEC_PSK

O script lê os nomes das variáveis de ambiente definidos no arquivo de especificação para obter o token do FortiGate e a API Key do Palo Alto.

As credenciais devem permanecer fora do código-fonte e do repositório Git.

### 4.2. Modo de simulação (Dry-run)

O comportamento padrão do script é o modo de simulação.

Execução:

```bash
python3 provision_ipsec.py --spec config/vpn_spec.example.json
```

Nesse modo:

- O arquivo de especificação é carregado.
- Os clientes dos fabricantes são inicializados.
- Os payloads e operações são preparados.
- O script apresenta as operações previstas.
- Nenhuma alteração é enviada aos equipamentos.

O modo padrão reduz o risco de execução acidental.

A implementação não possui um argumento explícito --dry-run, pois a simulação já é o comportamento padrão.

### 4.3. Provisionamento no FortiGate

O cliente FortiGate prepara as seguintes operações:

1. Criação ou tentativa de atualização da Phase 1.
2. Criação da Phase 2.
3. Criação de política de firewall no sentido LAN para túnel.
4. Criação de rotas estáticas para os prefixos remotos.

A política gerada utiliza:

- Interface de origem: interface LAN definida na especificação.
- Interface de destino: interface do túnel.
- Origem: all.
- Destino: all.
- Ação: accept.
- Serviço: ALL.
- NAT: desabilitado.

**Justificativa técnica sobre NAT e NAT Traversal (NAT-T):** no laboratório, a política de firewall do FortiGate utiliza NAT desabilitado para preservar os endereços originais das redes protegidas durante a comunicação pela VPN. Também é necessário garantir que não exista outra regra de NAT (SNAT ou DNAT) traduzindo indevidamente o tráfego destinado às redes remotas, aplicando a isenção de NAT (NAT exemption) quando necessária.

O NAT-T é um mecanismo diferente: permite encapsular o tráfego ESP em UDP/4500 quando o IKE detecta a presença de NAT entre os gateways IPsec. Sua utilização depende das condições de conectividade entre os peers, e não simplesmente da configuração de NAT na política de firewall.

No cenário de laboratório, os peers possuem endereçamento direto e não há tradução de endereços no caminho entre eles. Portanto, não existe necessidade de NAT-T nesse cenário. Em ambientes com NAT intermediário, o NAT-T deve ser habilitado e negociado de forma compatível entre os fabricantes.

A implementação atual utiliza somente o primeiro prefixo local e o primeiro prefixo remoto para os seletores da Phase 2.

As rotas estáticas são preparadas para todos os prefixos remotos informados.

A configuração de políticas adicionais, validação de objetos existentes e tratamento completo de duplicidades são melhorias futuras.

### 4.4. Provisionamento no Palo Alto

O cliente Palo Alto prepara as seguintes operações:

1. Configuração do IKE Gateway.
2. Configuração do IPsec Tunnel.
3. Configuração das rotas estáticas para as redes remotas.
4. Commit opcional das alterações.

A implementação utiliza os perfis criptográficos existentes no equipamento e referencia a interface WAN definida diretamente no código.

As operações são enviadas à configuração candidata do Palo Alto.

A implementação atual não configura automaticamente todos os componentes necessários para uma VPN completa em um equipamento sem configuração prévia, como:

- Perfis criptográficos IKE e IPsec.
- Proxy IDs.
- Security Zones.
- Security Policies.
- Endereçamento da interface de túnel.
- Associação completa das interfaces ao Virtual Router.

Esses itens precisam ser previamente configurados ou incorporados em uma evolução do projeto.

### 4.5. Controle de execução

O script possui os seguintes parâmetros:

| Parâmetro | Função |
|---|---|
| --spec | Define o arquivo JSON de especificação |
| --apply | Autoriza a execução das operações nos equipamentos |
| --confirm APPLY-VPN | Exige confirmação explícita da execução |
| --commit-pa | Solicita o commit no Palo Alto |

Exemplo de execução com confirmação:

```bash
python3 provision_ipsec.py \
  --spec config/vpn_spec.local.json \
  --apply \
  --confirm APPLY-VPN
```

Para solicitar também o commit do Palo Alto:

```bash
python3 provision_ipsec.py \
  --spec config/vpn_spec.local.json \
  --apply \
  --confirm APPLY-VPN \
  --commit-pa
```

A execução com --apply altera os equipamentos. Deve ser realizada somente após revisão da especificação, confirmação das credenciais e autorização para a mudança.

O script verifica a presença das credenciais e exige a confirmação literal APPLY-VPN antes de iniciar o provisionamento.

## 5. Desafios de automação multi-vendor

### 5.1. Diferenças entre fabricantes

FortiGate e Palo Alto possuem estruturas diferentes de configuração e gerenciamento.

No FortiGate, as alterações realizadas pela REST API são aplicadas diretamente à configuração do equipamento.

No Palo Alto, as alterações podem permanecer na configuração candidata até a execução do commit.

A automação precisa considerar essas diferenças e controlar a ordem das operações.

### 5.2. Compatibilidade criptográfica

Os dois equipamentos precisam utilizar propostas compatíveis de Phase 1 e Phase 2.

Diferenças nos seguintes parâmetros podem impedir a negociação:

- Versão do IKE.
- Algoritmo de criptografia.
- Algoritmo de autenticação e integridade.
- Grupo Diffie-Hellman.
- PFS.
- Lifetime.

O laboratório utiliza DES/SHA1 por limitação de compatibilidade observada no ambiente. Essa configuração é exclusivamente didática e não representa uma recomendação de segurança para produção.

### 5.3. Proxy IDs e rotas

Os seletores de tráfego devem representar corretamente as redes locais e remotas em cada equipamento.

Uma inversão de redes ou divergência nos seletores pode impedir a negociação da Phase 2.

Também é necessário garantir que existam rotas para as redes remotas nos dois lados.

A implementação atual prepara rotas estáticas, mas ainda não realiza uma validação automática completa da tabela de roteamento.

### 5.4. Idempotência e tratamento de erros

A implementação possui tratamento básico de respostas HTTP e uma tentativa de atualização para a Phase 1 do FortiGate.

As demais operações ainda não possuem uma rotina completa de consulta, comparação e atualização dos objetos existentes.

Também não existe rollback automático caso uma etapa falhe depois que outras alterações já tenham sido aplicadas.

A evolução do projeto deverá contemplar:

- Consulta prévia dos objetos.
- Comparação entre configuração atual e desejada.
- Atualização controlada de objetos.
- Tratamento específico de conflitos e duplicidades.
- Registro detalhado das respostas das APIs.
- Interrupção segura diante de falhas.

### 5.5. Segurança

As credenciais são obtidas por variáveis de ambiente.

O arquivo .env deve permanecer no .gitignore.

As seguintes medidas devem ser consideradas:

- Princípio do menor privilégio para tokens e contas administrativas.
- Restrição dos endereços autorizados a acessar as APIs.
- Proteção das chaves e arquivos de configuração.
- Não exposição de tokens ou PSK nos logs.
- Não publicação de credenciais no Git.
- Validação de certificados HTTPS em ambientes de produção.

No laboratório, a opção verify_ssl pode estar desabilitada para permitir conexões com certificados não confiáveis. Essa prática não deve ser reproduzida em produção.

## 6. Validação e monitoramento

### 6.1. Validação no FortiGate

Comandos utilizados para verificar o estado da VPN:

```text
get vpn ipsec tunnel summary
get vpn ipsec tunnel details
get router info routing-table details 10.10.200.0
```

Esses comandos permitem verificar o estado do túnel, as SAs e as rotas para as redes remotas.

A consulta por API também pode ser utilizada para monitoramento operacional.

A implementação atual não executa automaticamente essas verificações após o provisionamento.

### 6.2. Validação no Palo Alto

Comandos utilizados no modo operacional:

```text
show vpn ike-sa
show vpn ipsec-sa
show vpn flow
```

Exemplo de consulta XML:

```xml
<show>
  <vpn>
    <ipsec-sa/>
  </vpn>
</show>
```

Esses comandos permitem verificar as SAs IKE e IPsec e auxiliar no diagnóstico do tráfego.

A implementação atual não integra automaticamente essas consultas ao fluxo principal de provisionamento.

### 6.3. Testes de conectividade

A validação operacional deve incluir:

1. Verificação do estado da IKE SA.
2. Verificação do estado da IPsec SA.
3. Verificação dos seletores negociados.
4. Verificação das rotas para as redes remotas.
5. Testes de conectividade entre hosts das redes protegidas.
6. Verificação dos contadores de pacotes transmitidos e recebidos.

No laboratório, foi verificada a comunicação entre hosts das redes:

- FortiGate LAN: 10.20.10.11
- Palo Alto LAN: 10.10.200.11

Também foram consultadas as SAs nos dois equipamentos, com evidências de negociação IKEv2 e IPsec.

**Importante:** esses testes comprovam o funcionamento da VPN existente no laboratório. O script de provisionamento foi executado em modo dry-run e não deve ser apresentado como responsável pela criação dessa VPN.

### 6.4. Alertas e monitoramento futuro

A evolução da solução poderá incluir alertas para:

- Falha de autenticação na API.
- Equipamento indisponível.
- Falha na criação ou atualização de objetos.
- Falha no commit do Palo Alto.
- Phase 1 inativa.
- Phase 2 inativa.
- Ausência de tráfego após o estabelecimento.
- Falha nos testes de conectividade.

Os registros deverão conter data, equipamento, etapa executada, resultado e mensagem de erro, sem incluir informações sensíveis.

Atualmente, o script apresenta resultados HTTP das operações executadas, mas não possui um sistema completo de logging ou alertas.

## 7. Backup e rollback

Backup e rollback são componentes importantes para uma automação segura de mudanças em ambientes de rede.

O procedimento recomendado para uma evolução da solução é:

1. Realizar backup das configurações relevantes dos dois equipamentos.
2. Executar pré-validações.
3. Preparar as alterações.
4. Aplicar as alterações no FortiGate.
5. Preparar as alterações no Palo Alto.
6. Executar o commit no Palo Alto.
7. Validar as SAs e as rotas.
8. Testar a conectividade entre as redes.

Se ocorrer falha durante o processo:

- Registrar a etapa que falhou.
- Interromper a sequência de alterações.
- Avaliar o descarte das alterações pendentes no Palo Alto, quando aplicável.
- Restaurar ou compensar as alterações realizadas no FortiGate.
- Revalidar o estado dos dois equipamentos.

A operação envolve dois fabricantes e não possui garantia de atomicidade entre as alterações.

**Estado atual:** o código não implementa backup automático, restauração ou rollback. Esses procedimentos estão documentados como melhorias necessárias antes de uma utilização operacional em produção.

## 8. Estrutura do repositório Git

A estrutura atual do projeto é:

```text
vpn-ipsec-automation/
├── clients/
│   ├── __init__.py
│   ├── fortigate.py
│   └── paloalto.py
├── config/
│   └── vpn_spec.example.json
├── docs/
│   └── vpn-ipsec-automation-plan.md
├── provision_ipsec.py
├── .gitignore
```

Antes de publicar o projeto, devem ser observados os seguintes cuidados:

- Não versionar o arquivo .env.
- Não versionar arquivos com credenciais reais.
- Não publicar tokens ou PSK.
- Não incluir configurações completas de equipamentos contendo dados sensíveis.
- Manter somente exemplos de configuração sem credenciais reais.
- Documentar as dependências e instruções de execução.

O arquivo .gitignore já contempla a exclusão de .env, arquivos de ambiente, arquivos .bak, backups e arquivos compilados Python.

O arquivo de backup da documentação também não deve ser enviado ao repositório.

## 9. Considerações finais

O projeto demonstra o desenvolvimento de uma automação multi-vendor para VPN IPsec Site-to-Site utilizando Python, REST API do FortiGate e XML API do Palo Alto.

A implementação atual prepara operações de configuração de Phase 1, Phase 2, políticas e rotas no FortiGate, além de IKE Gateway, IPsec Tunnel e rotas no Palo Alto.

O modo dry-run, a confirmação explícita para execução e a utilização de variáveis de ambiente para credenciais representam mecanismos iniciais de controle e segurança.

Os testes realizados no laboratório permitiram validar a negociação IKEv2, as SAs IPsec, as rotas e a comunicação entre as redes protegidas.

Como próximos passos, destacam-se a implementação de pré-validação automática, idempotência completa, configuração de todos os componentes necessários no Palo Alto, backup, rollback, logging estruturado e testes operacionais integrados.

O objetivo é reduzir atividades manuais, padronizar configurações, melhorar a rastreabilidade das mudanças e facilitar a operação de ambientes de rede multi-vendor.
