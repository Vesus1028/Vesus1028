---
name: modelo-blender
description: Use when creating or improving any 3D model, item, scene, render or animation in Blender for the Roblox bird game (modelo 3D, Blender, low poly, realista, .glb, item, animação).
---

# Modelos bonitos no Blender

A primeira versão nunca é a final. O resultado vem de renderizar, olhar e corrigir.
Responda em português simples: quem pede joga e edita pelo celular.

## Preparar
1. `python -c "import bpy"`. Se faltar, crie um venv fora do repositório e rode `pip install bpy numpy pillow`.
   Importe `bpy` antes de `bmesh` e `mathutils`. Se não for possível rodar o Blender ou ver
   imagens, avise antes de começar.
2. Olhe a referência enviada e anote formas, cores e materiais. Sem referência, siga o estilo do jogo:
   veja `hatchery/renders/hatchery.png`, `enchant_table/renders/table_close.png` e `magic_feather/renders/feather_hero.png`.
3. Reaproveite o que existe em vez de começar do zero:

| Para | Veja |
|---|---|
| Realista, penas, madeira, ouro, cristal, casca, animação, luz | `hatchery/build_hatchery.py` |
| Som, brilho e montagem do vídeo | `hatchery/finish_video.py` |
| Assar texturas e exportar um modelo realista para o Roblox | `hatchery/export_game.py` |
| Low poly com textura pintada | `canoe/build_canoe.py`, `enchant_table/build_enchant_table.py` |
| Ajuda com nós de material, estúdio e render | `ice_net/build_ice_net.py` |

## Modelar
- Faça tudo por script, em uma pasta própria, com semente fixa para poder repetir.
- Não monte com cubos e esferas simples. Use curvas, perfis girados, tubos ao longo de um caminho e bordas chanfradas.
- Varie tamanho, ângulo e cor de cada peça repetida. Nada idêntico, nada perfeitamente reto.
- Low poly também precisa de silhueta boa, curvas suaves e proporção caprichada, sem ficar travado.
- Estilo do jogo: azul, ciano e roxo, detalhes em ouro, madeira quente, cristais e runas brilhantes.

## Material e luz
- Nada de cor lisa: misture ruído na cor e no relevo, desgaste, musgo ou brilho nas bordas.
- Luz principal, preenchimento fraco e contorno forte de outra cor. Fundo que destaque o objeto.
- Se uma parte brilhante virar branco puro, baixe a força da luz.

## Olhar e corrigir (obrigatório, pelo menos 3 vezes)
1. Renderize pequeno e rápido, de frente, de costas e de perto.
2. ABRA a imagem e liste os defeitos: peça flutuando ou atravessando, emenda, dobra em tubo,
   repetição visível, cor lavada, parte estourada, objeto cortado no quadro.
3. Corrija e repita até não achar mais nada. Só então faça o render final.

## Exportar para o Roblox
- `.glb`, menos de 20 mil triângulos por malha, texturas assadas de até 1024 px.
- O Roblox esconde o verso das faces: feche as peças ou duplique as faces finas, como penas.
- Separe em outra malha o que vai brilhar (Neon) ou se mexer.
- O importador não traz animação de objetos soltos: entregue o vídeo e as peças separadas para animar por script.
- Confira: `python .claude/skills/modelo-blender/check_model.py modelo.glb pasta_saida` e abra o `check.png` gerado.

## Render longo
Meça um quadro antes. Use poucas amostras com denoise e rode em segundo plano. Não ligue
`use_persistent_data` enquanto mede: ele ignora mudanças de amostra e de denoise.

## Entregar
Mande a imagem e o `.glb` na conversa, com número de triângulos, tamanho em studs e quais malhas usam Neon.
Diga o que não foi testado no Studio.
