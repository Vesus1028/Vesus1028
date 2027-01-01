--!strict
--[[
	CapturaRara  (ModuleScript)  ->  ReplicatedStorage

	Animação de captura de pássaro raro, low poly e compacta (~3 segundos).
	1. O pássaro surge no ponto da captura, com poucas penas e lascas.
	2. Dá uma volta curta por cima do jogador, batendo asas e depois planando.
	3. Fecha as asas e mergulha na mochila. As penas caem e somem no chão.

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
local PENAS_FINAL = 2

-- TEMPOS (segundos) -----------------------------------------------------
local T_SURGIR = 0.22
local T_VOO = 0.18 -- começa a se mover
local T_GUARDAR = 1.75 -- entra na mochila
local T_FIM = 3.2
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
		Vector3.new(3.1, 1.9, -0.3),
		Vector3.new(0.9, 3, 1.1),
		Vector3.new(-1.3, 2.4, 2.1),
		Vector3.new(0, 0.6, 1),
	}

	local parametros = RaycastParams.new()
	parametros.FilterType = Enum.RaycastFilterType.Exclude
	parametros.FilterDescendantsInstances = { personagem, pasta }
	local nascimento = raiz.CFrame:PointToWorldSpace(inicio)
	local batida = workspace:Raycast(nascimento + Vector3.new(0, 1, 0), Vector3.new(0, -30, 0), parametros)
	local chao = if batida then batida.Position.Y else raiz.Position.Y - 3

	local penas, lascas = {}, {}
	local function soltarPena(pos: Vector3, agora: number, forca: number)
		local ang = rng:NextNumber(0, math.pi * 2)
		table.insert(penas, {
			grupo = criarPena(pasta, tom(cor, rng:NextNumber(-0.3, 0.35))),
			nasceu = agora,
			pos = pos,
			impulso = Vector3.new(cos(ang), rng:NextNumber(0.5, 1.3), sin(ang)) * forca,
			giro = rng:NextNumber(0, 6.28),
			fase = rng:NextNumber(0, 6.28),
			queda = rng:NextNumber(1.9, 2.6),
			escala = rng:NextNumber(0.85, 1.2),
		})
	end
	local function soltarLascas(pos: Vector3, agora: number, quantas: number, forca: number)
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
		-- sai devagar, mantém o ritmo e acelera no mergulho
		local u = 0.35 * s + 0.65 * s * s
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
		local k = clamp(t / T_SURGIR, 0, 1) - 1
		local escala = (1 + 2.7 * k ^ 3 + 1.7 * k ^ 2) * (1 - 0.85 * suave(0.86, 1, s)) * TAMANHO
		escala = math.max(escala, 0.02)

		-- bate forte na subida, plana na volta e fecha as asas no mergulho
		local planar = suave(0.5, 0.64, s)
		local fechar = suave(0.76, 0.93, s)
		fase += dt * 2 * math.pi * (5 - 1.6 * s)
		local bater = 1 - planar
		-- descida da asa mais rápida que a subida; a ponta atrasa em relação à base
		local angDentro = rad(12) + rad(44) * bater * cos(fase + 0.35 * sin(fase))
		local angFora = rad(-6) + rad(36) * bater * cos(fase - 0.95)
		angDentro = angDentro * (1 - fechar) + rad(28) * fechar

		local cf = CFrame.lookAt(pos, pos + dir)
			* CFrame.new(0, -0.1 * bater * cos(fase), 0)
			* CFrame.Angles(rad(8) * bater, 0, inclinacao)

		local muda = math.abs(escala - escalaAnterior) > 1e-4
		escalaAnterior = escala
		mover(corpo, cf, escala, muda)
		for _, asa in asas do
			local l = asa.lado
			local ombro = cf * CFrame.new(0.14 * l * escala, 0.1 * escala, 0)
				* CFrame.Angles(0, -l * rad(38) * fechar, 0)
				* CFrame.Angles(0, 0, l * angDentro)
			local punho = ombro * CFrame.new(0.5 * l * escala, 0, 0)
				* CFrame.Angles(0, -l * rad(48) * fechar, 0)
				* CFrame.Angles(0, 0, l * angFora * (1 - fechar))
			mover(asa.dentro, ombro, escala, muda)
			mover(asa.fora, punho, escala, muda)
		end

		-- duas penas se soltam durante as batidas
		if soltas < 2 and s > 0.2 + soltas * 0.2 then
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
			soltarLascas(pos, t, 5, 3.2)
			for _ = 1, PENAS_FINAL do
				soltarPena(pos, t, 1.8)
			end
			if op.aoGuardar then
				task.spawn(op.aoGuardar)
			end
		end
	end

	local function particulas()
		for i = #lascas, 1, -1 do
			local l = lascas[i]
			local vida = t - l.nasceu
			if vida >= VIDA_LASCA then
				l.grupo[1].part:Destroy()
				table.remove(lascas, i)
			else
				local pos = l.pos + l.impulso * ((1 - exp(-6 * vida)) / 6 * 2) - Vector3.new(0, 3 * vida * vida, 0)
				local e = 1 - (vida / VIDA_LASCA) ^ 2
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

	soltarLascas(nascimento, 0, 7, 4)
	for _ = 1, PENAS_CAPTURA do
		soltarPena(nascimento, 0, 2)
	end

	local function quadro(dt: number)
		t += dt
		if not raiz:IsDescendantOf(workspace) or (t >= T_FIM) or (guardado and #penas == 0 and #lascas == 0) then
			encerrar()
			return
		end
		table.clear(partes)
		table.clear(cframes)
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
