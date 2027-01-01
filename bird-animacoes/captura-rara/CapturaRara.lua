--!strict
--[[
	CapturaRara  (ModuleScript)  ->  ReplicatedStorage

	Animação de captura de pássaro raro, low poly e compacta (~6 segundos).
	1. Lascas se juntam no ponto da captura e o pássaro surge, soltando penas.
	2. Dá uma volta completa no jogador: bate asas, plana com rastro e gira no ar.
	3. Freia atrás do jogador, fecha as asas e mergulha na mochila.
	4. Penas sobem em espiral em volta do jogador, caem e somem no chão.

	Não precisa de mesh, textura nem upload: tudo é montado com WedgeParts.
	Roda só no CLIENTE.

	Uso:
		local CapturaRara = require(ReplicatedStorage.CapturaRara)
		CapturaRara.tocar(personagem)
		CapturaRara.tocar(personagem, {
			cor = Color3.fromRGB(214, 48, 74), -- cor do pássaro
			origem = Vector3.new(0, 5, 0),     -- onde o pássaro foi capturado
			aoGuardar = function() end,        -- quando ele entra na mochila
		})
]]

local RunService = game:GetService("RunService")

-- AJUSTES ---------------------------------------------------------------
local TAMANHO = 1.15 -- escala do pássaro (1 = cerca de 2,7 studs de asa a asa)
local COR_PADRAO = Color3.fromRGB(214, 48, 74)
local COR_BICO = Color3.fromRGB(240, 176, 64)
local DISTANCIA_MAXIMA = 150 -- além disso da câmera, nem cria o efeito
local PENAS_CAPTURA = 5
local PENAS_VOO = 4
local PENAS_ESPIRAL = 6

-- TEMPOS (segundos) -----------------------------------------------------
local T_JUNTAR = 0.24 -- lascas se juntam; o pássaro nasce no fim disso
local T_SURGIR = 0.24 -- quanto ele leva para crescer
local T_VOO = 0.4 -- começa a se mover
local T_GUARDAR = 3.1 -- entra na mochila
local T_FIM = 7 -- limite de segurança
local VIDA_RASTRO = 0.32
local T_ESPIRAL = 0.75
local VIDA_LASCA = 0.45
local VIDA_PENA = 1.9

local ESPESSURA = 0.035
local rad, sin, cos, exp, clamp = math.rad, math.sin, math.cos, math.exp, math.clamp

export type Opcoes = {
	cor: Color3?,
	origem: Vector3?,
	aoGuardar: (() -> ())?,
}

type Peca = { part: BasePart, offset: CFrame, size: Vector3 }
type Grupo = { Peca }

local function suave(a: number, b: number, x: number): number
	local t = clamp((x - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)
end

local function tom(cor: Color3, brilho: number): Color3
	if brilho > 0 then
		return cor:Lerp(Color3.new(1, 1, 1), brilho)
	end
	return cor:Lerp(Color3.new(0.1, 0.02, 0.06), -brilho)
end

-- GEOMETRIA -------------------------------------------------------------
local function novaPeca(pasta: Instance, grupo: Grupo, classe: string, size: Vector3, offset: CFrame, cor: Color3)
	local p = Instance.new(classe) :: BasePart
	p.Anchored = true
	p.CanCollide = false
	p.CanTouch = false
	p.CanQuery = false
	p.CastShadow = false
	p.Material = Enum.Material.SmoothPlastic
	p.Color = cor
	p.Size = size
	p.Parent = pasta
	table.insert(grupo, { part = p, offset = offset, size = size })
end

-- Qualquer triângulo = dois wedges encostados.
local function triangulo(pasta: Instance, grupo: Grupo, a: Vector3, b: Vector3, c: Vector3, cor: Color3)
	local ab, ac, bc = b - a, c - a, c - b
	local abd, acd, bcd = ab:Dot(ab), ac:Dot(ac), bc:Dot(bc)
	if abd > acd and abd > bcd then
		a, c = c, a
	elseif acd > bcd and acd > abd then
		a, b = b, a
	end
	ab, ac, bc = b - a, c - a, c - b

	local direita = ac:Cross(ab).Unit
	local cima = bc:Cross(direita).Unit
	local tras = bc.Unit
	local altura = math.abs(ab:Dot(cima))
	local l1, l2 = math.abs(ab:Dot(tras)), math.abs(ac:Dot(tras))

	if l1 > 0.005 then
		novaPeca(pasta, grupo, "WedgePart", Vector3.new(ESPESSURA, altura, l1),
			CFrame.fromMatrix((a + b) / 2, direita, cima, tras), cor)
	end
	if l2 > 0.005 then
		novaPeca(pasta, grupo, "WedgePart", Vector3.new(ESPESSURA, altura, l2),
			CFrame.fromMatrix((a + c) / 2, -direita, cima, -tras), cor)
	end
end

local function anel(z: number, y: number, rx: number, ry: number): { Vector3 }
	return {
		Vector3.new(0, y + ry, z),
		Vector3.new(rx, y, z),
		Vector3.new(0, y - ry, z),
		Vector3.new(-rx, y, z),
	}
end

local function criarPassaro(pasta: Instance, cor: Color3)
	local costas, peito = cor, tom(cor, 0.5)
	local escuro, claro = tom(cor, -0.5), tom(cor, 0.22)

	local corpo: Grupo = {}
	local bico = Vector3.new(0, 0.03, -0.8)
	local a1 = anel(-0.6, 0.06, 0.07, 0.07)
	local a2 = anel(-0.42, 0.09, 0.17, 0.17)
	local a3 = anel(-0.02, -0.01, 0.24, 0.24)
	local rabo = Vector3.new(0, 0.03, 0.62)
	for i = 1, 4 do
		local j = i % 4 + 1
		local corFace = if i == 1 or i == 4 then costas else peito
		triangulo(pasta, corpo, bico, a1[i], a1[j], COR_BICO)
		triangulo(pasta, corpo, a1[i], a2[i], a2[j], corFace)
		triangulo(pasta, corpo, a1[i], a1[j], a2[j], corFace)
		triangulo(pasta, corpo, a2[i], a3[i], a3[j], corFace)
		triangulo(pasta, corpo, a2[i], a2[j], a3[j], corFace)
		triangulo(pasta, corpo, a3[i], a3[j], rabo, corFace)
	end
	for _, lado in { -1, 1 } do
		novaPeca(pasta, corpo, "Part", Vector3.new(0.05, 0.06, 0.06),
			CFrame.new(0.115 * lado, 0.15, -0.46), Color3.fromRGB(24, 18, 22))
	end
	-- cauda em leque
	local base = Vector3.new(0, 0.05, 0.42)
	triangulo(pasta, corpo, base, Vector3.new(-0.09, 0.03, 1.1), Vector3.new(0.09, 0.03, 1.1), costas)
	triangulo(pasta, corpo, base, Vector3.new(-0.3, 0, 0.98), Vector3.new(-0.1, 0, 1.06), escuro)
	triangulo(pasta, corpo, base, Vector3.new(0.3, 0, 0.98), Vector3.new(0.1, 0, 1.06), escuro)

	local asas = {}
	for _, lado in { -1, 1 } do
		local function v(x: number, y: number, z: number)
			return Vector3.new(x * lado, y, z)
		end
		local dentro: Grupo, fora: Grupo = {}, {}
		-- origem no ombro
		triangulo(pasta, dentro, v(0, 0, -0.22), v(0.5, 0, -0.32), v(0.5, 0, 0.3), costas)
		triangulo(pasta, dentro, v(0, 0, -0.22), v(0, 0, 0.28), v(0.5, 0, 0.3), claro)
		-- origem no punho: três penas longas
		triangulo(pasta, fora, v(0, 0, -0.32), v(0.28, 0, 0.1), v(0.84, 0, 0), escuro)
		triangulo(pasta, fora, v(0, -0.02, -0.3), v(0.16, -0.02, 0.24), v(0.7, -0.02, 0.28), costas)
		triangulo(pasta, fora, v(0, -0.04, -0.28), v(0, -0.04, 0.3), v(0.42, -0.04, 0.46), escuro)
		table.insert(asas, { lado = lado, dentro = dentro, fora = fora })
	end
	return corpo, asas
end

local function criarPena(pasta: Instance, cor: Color3): Grupo
	local g: Grupo = {}
	local ponta, base = Vector3.new(0, 0, -0.3), Vector3.new(0, 0, 0.24)
	-- metades inclinadas: dão a dobra no meio da pena
	triangulo(pasta, g, ponta, base, Vector3.new(0.1, 0.035, 0.04), cor)
	triangulo(pasta, g, ponta, base, Vector3.new(-0.1, 0.035, 0.04), tom(cor, -0.22))
	novaPeca(pasta, g, "Part", Vector3.new(0.025, 0.025, 0.2), CFrame.new(0, 0, 0.3), tom(cor, 0.65))
	return g
end

-- Curva Catmull-Rom pelos pontos do voo (espaço do personagem).
local function curva(p: { Vector3 }, u: number): Vector3
	local n = #p - 1
	local x = clamp(u, 0, 1) * n
	local i = math.min(math.floor(x), n - 1)
	local t = x - i
	local b, c = p[i + 1], p[i + 2]
	local a = p[i] or (b * 2 - c)
	local d = p[i + 3] or (c * 2 - b)
	return (b * 2 + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * (t * t) + (b * 3 - a - c * 3 + d) * (t * t * t)) * 0.5
end

-- EFEITO ----------------------------------------------------------------
local CapturaRara = {}

function CapturaRara.tocar(personagem: Model, opcoes: Opcoes?)
	local op: Opcoes = opcoes or {}
	local raiz = personagem and personagem:FindFirstChild("HumanoidRootPart") :: BasePart?
	local camera = workspace.CurrentCamera
	if not raiz or (camera and (camera.CFrame.Position - raiz.Position).Magnitude > DISTANCIA_MAXIMA) then
		if op.aoGuardar then
			task.spawn(op.aoGuardar)
		end
		return
	end

	local cor = op.cor or COR_PADRAO
	local rng = Random.new()
	local pasta = Instance.new("Folder")
	pasta.Name = "CapturaRara"
	pasta.Parent = workspace

	local corpo, asas = criarPassaro(pasta, cor)
	local inicio = if op.origem then raiz.CFrame:PointToObjectSpace(op.origem) else Vector3.new(3.1, 0.4, -1.6)
	local caminho = {
		inicio,
		Vector3.new(3, 1.3, 0.6),
		Vector3.new(0.6, 2, 2.6),
		Vector3.new(-2.6, 2.5, 0.8),
		Vector3.new(-1.6, 3, -2),
		Vector3.new(1.6, 3.3, -1.6),
		Vector3.new(1.7, 3.2, 1.1),
		Vector3.new(0.1, 2.6, 2.2), -- freia aqui antes do mergulho
		Vector3.new(0, 0.6, 1),
	}

	local parametros = RaycastParams.new()
	parametros.FilterType = Enum.RaycastFilterType.Exclude
	parametros.FilterDescendantsInstances = { personagem, pasta }
	local nascimento = raiz.CFrame:PointToWorldSpace(inicio)
	local batida = workspace:Raycast(nascimento + Vector3.new(0, 1, 0), Vector3.new(0, -30, 0), parametros)
	local chao = if batida then batida.Position.Y else raiz.Position.Y - 3

	local penas, lascas, rastros, espiral = {}, {}, {}, {}
	local function soltarPena(pos: Vector3, agora: number, forca: number, pronta: Grupo?, cfInicial: CFrame?)
		local ang = rng:NextNumber(0, math.pi * 2)
		table.insert(penas, {
			grupo = pronta or criarPena(pasta, tom(cor, rng:NextNumber(-0.3, 0.35))),
			cfInicial = cfInicial,
			nasceu = agora,
			pos = pos,
			impulso = Vector3.new(cos(ang), rng:NextNumber(0.5, 1.3), sin(ang)) * forca,
			giro = rng:NextNumber(0, 6.28),
			fase = rng:NextNumber(0, 6.28),
			queda = rng:NextNumber(1.9, 2.6),
			escala = if pronta then 1 else rng:NextNumber(0.85, 1.2),
		})
	end
	local function soltarLascas(pos: Vector3, agora: number, quantas: number, forca: number, juntar: boolean?)
		for i = 1, quantas do
			local ang = (i + rng:NextNumber(-0.3, 0.3)) / quantas * math.pi * 2
			local g: Grupo = {}
			local s = rng:NextNumber(0.16, 0.28)
			novaPeca(pasta, g, "WedgePart", Vector3.new(s * 0.6, s, s), CFrame.identity, tom(cor, rng:NextNumber(0.2, 0.75)))
			table.insert(lascas, {
				grupo = g,
				nasceu = agora,
				pos = pos,
				impulso = Vector3.new(cos(ang), rng:NextNumber(0.1, 0.9), sin(ang)) * forca,
				giro = rng:NextNumber(4, 9),
				juntar = juntar,
			})
		end
	end

	-- Todas as peças se movem numa única chamada por quadro.
	local partes: { BasePart }, cframes: { CFrame } = {}, {}
	local function mover(grupo: Grupo, cf: CFrame, escala: number, redimensionar: boolean)
		for _, p in grupo do
			if redimensionar then
				p.part.Size = p.size * escala
			end
			table.insert(partes, p.part)
			table.insert(cframes, cf * (p.offset.Rotation + p.offset.Position * escala))
		end
	end

	local t, fase, inclinacao = 0, 0, 0
	local proximoRisco = 0

	-- Faixa fina entre a posição anterior e a atual da ponta da asa.
	local pontas: { Vector3? } = {}
	local function riscar(i: number, atual: Vector3)
		local antes = pontas[i]
		pontas[i] = atual
		if antes and (atual - antes).Magnitude > 0.02 then
			local g: Grupo = {}
			local comprimento = (atual - antes).Magnitude * 1.1
			novaPeca(pasta, g, "Part", Vector3.new(0.05, 0.05, comprimento), CFrame.identity, tom(cor, 0.7))
			table.insert(rastros, { part = g[1].part, cf = CFrame.lookAt((antes + atual) / 2, atual), comprimento = comprimento, nasceu = t })
		end
	end

	local guardado = false
	local soltas = 0
	local escalaAnterior = -1
	local conexao: RBXScriptConnection

	local function encerrar()
		conexao:Disconnect()
		pasta:Destroy()
		if not guardado and op.aoGuardar then
			guardado = true
			task.spawn(op.aoGuardar)
		end
	end

	local function passaro(dt: number)
		local base = raiz.CFrame
		local s = clamp((t - T_VOO) / (T_GUARDAR - T_VOO), 0, 1)
		-- dá a volta, freia atrás do jogador e acelera no mergulho
		local volta = (#caminho - 2) / (#caminho - 1)
		local x = clamp(s / 0.87, 0, 1)
		local u = volta * (0.5 * x + 0.5 * suave(0, 1, x))
		if s > 0.87 then
			u = volta + (1 - volta) * ((s - 0.87) / 0.13) ^ 2
		end
		local pos = base:PointToWorldSpace(curva(caminho, u))
		local frente = base:VectorToWorldSpace(curva(caminho, math.min(u + 0.03, 1)) - curva(caminho, math.min(u, 0.97)))
		local depois = base:VectorToWorldSpace(curva(caminho, math.min(u + 0.1, 1)) - curva(caminho, math.min(u + 0.07, 0.97)))

		-- achata a direção para ele não apontar para o céu ao subir
		local dir = Vector3.new(frente.X, frente.Y * 0.55, frente.Z)
		if dir.Magnitude < 1e-4 then
			dir = base.LookVector
		end
		local curvaLado = 0
		if frente.Magnitude > 1e-4 and depois.Magnitude > 1e-4 then
			curvaLado = frente.Unit:Cross(depois.Unit).Y
		end
		inclinacao += (clamp(curvaLado * 1.6, -0.7, 0.7) - inclinacao) * (1 - exp(-10 * dt))

		-- surge passando um pouco do tamanho e assentando; encolhe ao entrar na mochila
		local k = clamp((t - T_JUNTAR) / T_SURGIR, 0, 1) - 1
		local escala = (1 + 2.7 * k ^ 3 + 1.7 * k ^ 2) * (1 - 0.85 * suave(0.93, 1, s)) * TAMANHO
		escala = math.max(escala, 0.02)

		-- bate na subida, plana com um giro completo, bate para frear e fecha no mergulho
		local planar = suave(0.32, 0.42, s) - suave(0.68, 0.75, s)
		local fechar = suave(0.86, 0.94, s)
		local girar = suave(0.47, 0.66, s)
		local encolher = math.max(fechar, 0.55 * sin(girar * math.pi)) -- recolhe as asas no giro
		fase += dt * 2 * math.pi * (if s > 0.7 then 5.5 else 4.2)
		local bater = 1 - planar
		-- descida da asa mais rápida que a subida; a ponta atrasa em relação à base
		local angDentro = rad(12) + rad(44) * bater * cos(fase + 0.35 * sin(fase))
		local angFora = rad(-6) + rad(36) * bater * cos(fase - 0.95)
		angDentro = angDentro * (1 - fechar) + rad(28) * fechar

		local cf = CFrame.lookAt(pos, pos + dir)
			* CFrame.new(0, -0.1 * bater * cos(fase), 0)
			* CFrame.Angles(rad(8) * bater + rad(22) * suave(0.72, 0.8, s) * (1 - fechar), 0, inclinacao + girar * 2 * math.pi)

		local muda = math.abs(escala - escalaAnterior) > 1e-4
		escalaAnterior = escala
		mover(corpo, cf, escala, muda)
		local riscando = planar > 0.35 and t >= proximoRisco
		if riscando then
			proximoRisco = t + 0.03
		end
		for i, asa in asas do
			local l = asa.lado
			local ombro = cf * CFrame.new(0.14 * l * escala, 0.1 * escala, 0)
				* CFrame.Angles(0, -l * rad(38) * encolher, 0)
				* CFrame.Angles(0, 0, l * angDentro)
			local punho = ombro * CFrame.new(0.5 * l * escala, 0, 0)
				* CFrame.Angles(0, -l * rad(48) * encolher, 0)
				* CFrame.Angles(0, 0, l * angFora * (1 - fechar))
			mover(asa.dentro, ombro, escala, muda)
			mover(asa.fora, punho, escala, muda)
			if riscando then
				riscar(i, (punho * CFrame.new(0.8 * l * escala, 0, 0)).Position)
			end
		end

		-- algumas penas se soltam pelo caminho
		if soltas < PENAS_VOO and s > 0.14 + soltas * 0.19 then
			soltas += 1
			soltarPena(pos, t, 0.9)
		end

		if s >= 1 then
			guardado = true
			for _, g in { corpo, asas[1].dentro, asas[1].fora, asas[2].dentro, asas[2].fora } do
				for _, p in g do
					p.part:Destroy()
				end
			end
			table.clear(partes)
			table.clear(cframes)
			soltarLascas(pos, t, 7, 4)
			for i = 1, PENAS_ESPIRAL do
				table.insert(espiral, {
					grupo = criarPena(pasta, tom(cor, rng:NextNumber(-0.3, 0.35))),
					angulo = (i / PENAS_ESPIRAL) * math.pi * 2,
					altura = rng:NextNumber(1.2, 2.6),
					nasceu = t,
				})
			end
			if op.aoGuardar then
				task.spawn(op.aoGuardar)
			end
		end
	end

	local function particulas()
		for i = #rastros, 1, -1 do
			local r = rastros[i]
			local vida = (t - r.nasceu) / VIDA_RASTRO
			if vida >= 1 then
				r.part:Destroy()
				table.remove(rastros, i)
			else
				local w = 0.05 * (1 - vida)
				r.part.Size = Vector3.new(w, w, r.comprimento)
				r.part.Transparency = 0.15 + 0.6 * vida
				table.insert(partes, r.part)
				table.insert(cframes, r.cf)
			end
		end
		for i = #espiral, 1, -1 do
			local e = espiral[i]
			local vida = (t - e.nasceu) / T_ESPIRAL
			-- abre rápido, sobe girando e perde força
			local k = 1 - (1 - math.min(vida, 1)) ^ 2
			local ang = e.angulo + k * rad(250)
			local raio = 0.9 + 1.2 * k
			local centro = raiz.Position
			local pos = centro + Vector3.new(cos(ang) * raio, -0.6 + (e.altura + 0.6) * k, sin(ang) * raio)
			local cf = CFrame.lookAt(pos, pos + Vector3.new(-sin(ang), 0.5 * (1 - k), cos(ang))) * CFrame.Angles(0, 0, rad(35))
			mover(e.grupo, cf, math.max(suave(0, 0.25, vida), 0.05) * TAMANHO, vida < 0.35)
			if vida >= 1 then
				soltarPena(pos, t, 0.35, e.grupo, cf)
				table.remove(espiral, i)
			end
		end
		for i = #lascas, 1, -1 do
			local l = lascas[i]
			local vida = t - l.nasceu
			if vida >= VIDA_LASCA then
				l.grupo[1].part:Destroy()
				table.remove(lascas, i)
			else
				local recuo = if l.juntar then VIDA_LASCA - vida else vida
				local pos = l.pos + l.impulso * ((1 - exp(-6 * recuo)) / 6 * 2) - Vector3.new(0, 3 * recuo * recuo, 0)
				local e = 1 - (vida / VIDA_LASCA) ^ 2
				if l.juntar then
					e = suave(VIDA_LASCA - T_JUNTAR, VIDA_LASCA - T_JUNTAR + 0.1, vida) * (1 - 0.5 * vida / VIDA_LASCA)
				end
				mover(l.grupo, CFrame.new(pos) * CFrame.Angles(vida * l.giro, vida * l.giro * 0.7, 0), math.max(e, 0.05), true)
			end
		end
		for i = #penas, 1, -1 do
			local p = penas[i]
			local vida = t - p.nasceu
			if vida >= VIDA_PENA then
				for _, peca in p.grupo do
					peca.part:Destroy()
				end
				table.remove(penas, i)
			else
				-- impulso freado pelo ar + queda com velocidade limite + balanço de folha
				local solta = suave(0.15, 0.7, vida)
				local ang = p.fase + vida * 4.6
				local lado = Vector3.new(cos(p.giro), 0, sin(p.giro))
				local pos = p.pos
					+ p.impulso * ((1 - exp(-4 * vida)) / 4 * 2.2)
					+ lado * (sin(ang) * 0.38 * solta)
				local caiu = p.queda * (vida - (1 - exp(-3 * vida)) / 3) - math.abs(cos(ang)) * 0.1 * solta
				local y = math.max(pos.Y - caiu, chao + 0.05)
				local noAr = clamp((y - chao - 0.05) / 0.5, 0, 1)
				local cf = CFrame.new(pos.X, y, pos.Z)
					* CFrame.Angles(0, p.giro + vida * 0.9, 0)
					* CFrame.Angles(rad(18) * sin(ang * 0.7) * noAr, 0, rad(42) * cos(ang) * noAr)
				if p.cfInicial then
					-- veio da espiral: passa aos poucos para a queda, sem tranco
					cf = (p.cfInicial.Rotation:Lerp(cf.Rotation, suave(0, 0.35, vida))) + cf.Position
				end
				mover(p.grupo, cf, p.escala * TAMANHO, vida < 0.05)
				local some = suave(VIDA_PENA - 0.4, VIDA_PENA, vida)
				if some > 0 then
					for _, peca in p.grupo do
						peca.part.Transparency = some
					end
				end
			end
		end
	end

	soltarLascas(nascimento, T_JUNTAR - VIDA_LASCA, 8, 7, true)
	local nasceu = false

	local function quadro(dt: number)
		t += dt
		if not raiz:IsDescendantOf(workspace) or (t >= T_FIM) or (guardado and #penas == 0 and #lascas == 0 and #rastros == 0 and #espiral == 0) then
			encerrar()
			return
		end
		table.clear(partes)
		table.clear(cframes)
		if not nasceu and t >= T_JUNTAR then
			nasceu = true
			soltarLascas(nascimento, t, 7, 4)
			for _ = 1, PENAS_CAPTURA do
				soltarPena(nascimento, t, 2)
			end
		end
		if not guardado then
			passaro(dt)
		end
		particulas()
		workspace:BulkMoveTo(partes, cframes, Enum.BulkMoveMode.FireCFrameChanged)
	end

	conexao = RunService.PreRender:Connect(quadro)
	quadro(1 / 240) -- posiciona tudo antes do primeiro quadro aparecer
end

return CapturaRara
