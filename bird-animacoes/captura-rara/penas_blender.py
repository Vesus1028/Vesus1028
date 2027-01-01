"""Modela as 3 penas low poly da captura rara e exporta Penas.glb.
Uso: blender -b --factory-startup -P penas_blender.py -- <pasta_saida>
Comprimento no eixo Y, ponta em +Y, cima em +Z. 1 unidade = 1 stud.
A cor de vértice vai em cinza: no Roblox ela multiplica a Color da MeshPart,
então a mesma malha serve para qualquer cor de pássaro."""
import bpy, math, sys, os
from mathutils import Vector

saida = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "."
bpy.ops.wm.read_factory_settings(use_empty=True)
mat = bpy.data.materials.new("Pena")
mat.use_nodes = True
nt = mat.node_tree
cor = nt.nodes.new("ShaderNodeVertexColor"); cor.layer_name = "Col"
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Roughness"].default_value = .85
nt.links.new(cor.outputs[0], bsdf.inputs["Base Color"])


class Malha:
    def __init__(s): s.v, s.f, s.c = [], [], []
    def ponto(s, p): s.v.append(Vector(p)); return len(s.v) - 1
    def face(s, idx, c): s.f.append(idx); s.c.append(c)

    def chapa(s, pontos, espessura, cima, baixo):
        """Polígono fino e fechado (frente, verso e borda)."""
        n = len(pontos)
        normal = (pontos[1] - pontos[0]).cross(pontos[-1] - pontos[0]).normalized()
        if normal.z < 0: pontos = pontos[::-1]; normal = -normal
        a = [s.ponto(p + normal * espessura / 2) for p in pontos]
        b = [s.ponto(p - normal * espessura / 2) for p in pontos]
        s.face(a, cima); s.face(b[::-1], baixo)
        for i in range(n):
            j = (i + 1) % n
            s.face([a[i], b[i], b[j], a[j]], (cima + baixo) / 2)

    def haste(s, pts, raios, tom):
        aneis = []
        for p, r in zip(pts, raios):
            aneis.append([s.ponto(p + Vector((math.cos(k * math.tau / 4) * r, 0, math.sin(k * math.tau / 4) * r))) for k in range(4)])
        for a, b in zip(aneis, aneis[1:]):
            for k in range(4): s.face([a[k], b[k], b[(k + 1) % 4], a[(k + 1) % 4]], tom)
        s.face(aneis[0], tom); s.face(aneis[-1][::-1], tom)

    def objeto(s, nome):
        me = bpy.data.meshes.new(nome)
        me.from_pydata(s.v, [], s.f); me.update()
        at = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        for p, c in zip(me.polygons, s.c):
            for l in p.loop_indices: at.data[l].color = (c, c, c, 1)
        me.materials.append(mat)
        o = bpy.data.objects.new(nome, me); bpy.context.collection.objects.link(o)
        bpy.context.view_layer.objects.active = o; o.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.mesh.quads_convert_to_tris()
        bpy.ops.object.mode_set(mode="OBJECT"); o.select_set(False)
        return o


def eixo(t, curva, arco):
    """Linha central: entorta para o lado e faz um arco para cima."""
    return Vector((curva * t ** 2.2, t, arco * math.sin(t * math.pi * .9)))


def pena(nome, filas, largura, curva, arco, cortes, varre, cabo):
    m = Malha()
    def larg(t):  # estreita na base, cheia no meio, ponta arredondada
        return max(0, min(1, (t / .22)) ** .7 * (1 - max(0, (t - .55) / .45) ** 2.4))
    for lado, fator in ((1, .62), (-1, 1)):
        for i in range(filas):
            t0, t1 = i / filas, (i + 1) / filas
            y0, y1 = cabo + t0 * (1 - cabo), cabo + t1 * (1 - cabo)
            a, b = eixo(y0, curva, arco), eixo(y1, curva, arco)
            def borda(t, base, encolhe=1):
                w = larg(t) * largura * fator * encolhe
                # as barbas varrem para a ponta e dobram em V
                return base + Vector((lado * w, varre * w, w * .28))
            # nos cortes a fileira termina antes e abre uma fenda
            fenda = (lado, i) in cortes
            p0 = borda(max(t0, .035), a)
            p1 = borda(t1, b, .74 if fenda else 1)
            if fenda: p1 = p0.lerp(p1, .86)
            tom = .93 - .5 * ((t0 + t1) / 2) ** 1.5 - (.1 if lado < 0 else 0) - (.05 if i % 2 else 0)
            if i == filas - 1:
                m.chapa([a, p0, b], .012, tom, tom * .8)
            else:  # dois triângulos: face sempre plana, mais low poly
                m.chapa([a, p0, p1], .012, tom, tom * .8)
                m.chapa([a, p1, b], .012, tom * .94, tom * .76)
    ys = [0, cabo, .45, .8]
    m.haste([eixo(y, curva, arco) + Vector((0, 0, .004)) for y in ys], [.011, .014, .010, .003], 1)
    return m.objeto(nome)


objs = [
    pena("PenaGrande", 9, .15, .16, .10, {(-1, 3), (-1, 6), (1, 5)}, .75, .2),
    pena("PenaMedia", 6, .21, .10, .14, {(-1, 3), (1, 2)}, .6, .16),
    # penugem: curta, larga, muito curva e com a borda toda desfiada
    pena("Penugem", 7, .30, .24, .26, {(l, i) for l in (1, -1) for i in range(1, 6)}, .45, .12),
]
for o in objs:
    print(o.name, "tris", len(o.data.polygons), "tamanho", [round(x, 3) for x in o.dimensions])
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=os.path.join(saida, "Penas.glb"), export_format="GLB",
    export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_yup=True, export_animations=False)
