--!strict
--[[
	CapturaRara  (ModuleScript)  ->  ReplicatedStorage

	Animação de captura de pássaro raro: penas low poly em volta do jogador.
	1. As penas estouram no ponto da captura e são puxadas para o jogador.
	2. Dois anéis giram em sentidos opostos, com uma onda passando por eles.
	3. O redemoinho aperta, acelera e sobe em coluna acima da cabeça.
	4. Estoura no alto, e as penas caem balançando como folhas e somem.

	Não precisa de mesh, textura nem upload: tudo é montado com WedgeParts.
	Roda só no CLIENTE.

	Uso:
		local CapturaRara = require(ReplicatedStorage.CapturaRara)
		CapturaRara.tocar(personagem)
		CapturaRara.tocar(personagem, {
			cor = Color3.fromRGB(214, 48, 74), -- cor das penas
			origem = Vector3.new(0, 5, 0),     -- onde o pássaro foi capturado
			aoSoltar = function() end,         -- quando as penas se soltam
		})
]]

local RunService = game:GetService("RunService")

-- AJUSTES ---------------------------------------------------------------
local PENAS_GRANDES = 12 -- anel de fora
local PENAS_PEQUENAS = 18 -- anel de dentro, no sentido contrário (modelo mais leve)
local TAMANHO = 1.3 -- tamanho das penas
local RAIO = 2.3 -- distância das penas até o jogador, em studs
local VELOCIDADE = 3.6 -- velocidade do giro
local FORCA_ESTOURO = 6 -- o quanto as penas se abrem no final
local COR_PADRAO = Color3.fromRGB(214, 48, 74)
local DISTANCIA_MAXIMA = 150 -- além disso da câmera, nem cria o efeito

-- TEMPOS (segundos) -----------------------------------------------------
local T_CHEGAR = 1 -- do ponto da captura até o círculo
local T_SUBIR = 2.9 -- o redemoinho começa a apertar e subir
local T_SOLTAR = 4.1 -- estoura no alto e as penas caem
local VIDA_QUEDA = 2.7
local VIDA_LASCA = 0.45
local VIDA_RASTRO = 0.3

local ESPESSURA = 0.03
local rad, sin, cos, exp, clamp = math.rad, math.sin, math.cos, math.exp, math.clamp

export type Opcoes = {
	cor: Color3?,
	origem: Vector3?,
	aoSoltar: (() -> ())?,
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

-- Pena com a ponta para -Z: lâmina comprida e curva, um lado estreito e liso,
-- o outro mais largo e com um corte na borda, penugem clara perto do cabo.
local function criarPena(pasta: Instance, cor: Color3): Grupo
	local g: Grupo = {}
	local function v(x: number, y: number, z: number)
		return Vector3.new(x, y, z)
	end
	-- linha central, da base até a ponta
	local base, c1, c2, ponta = v(0, 0, 0.4), v(0, 0.06, 0.08), v(0.015, 0.05, -0.3), v(0.08, -0.05, -0.72)

	local claro, escuro = tom(cor, 0.12), tom(cor, -0.18)
	-- lado estreito
	local e1, e2 = v(0.075, 0.075, 0.12), v(0.1, 0.05, -0.42)
	triangulo(pasta, g, base, e1, c1, tom(claro, 0.5))
	triangulo(pasta, g, c1, e1, c2, claro)
	triangulo(pasta, g, e1, e2, c2, claro)
	triangulo(pasta, g, e2, ponta, c2, tom(claro, -0.25))
	-- lado largo, com o corte entre l2 e l3
	local l1, l2, corte, l3 = v(-0.12, 0.085, 0.16), v(-0.15, 0.09, -0.1), v(-0.06, 0.07, -0.12), v(-0.125, 0.06, -0.36)
	triangulo(pasta, g, base, l1, c1, tom(escuro, 0.5))
	triangulo(pasta, g, l1, l2, c1, escuro)
	triangulo(pasta, g, l2, corte, c1, escuro)
	triangulo(pasta, g, c1, corte, c2, escuro)
	triangulo(pasta, g, corte, l3, c2, tom(escuro, -0.1))
	triangulo(pasta, g, l3, ponta, c2, tom(escuro, -0.3))
	-- cabo
	novaPeca(pasta, g, "Part", Vector3.new(0.024, 0.024, 0.52),
		CFrame.lookAt(v(0, 0.025, 0.32), v(0, 0.075, 0.08)), tom(cor, 0.75))
	return g
end

-- Versão simples para as penas pequenas: quatro triângulos.
local function criarPenaPequena(pasta: Instance, cor: Color3): Grupo
	local g: Grupo = {}
	local base, meio, ponta = Vector3.new(0, 0, 0.36), Vector3.new(0, 0.03, -0.05), Vector3.new(0.05, -0.04, -0.5)
	for _, lado in { -1, 1 } do
		local c = if lado == 1 then tom(cor, 0.12) else tom(cor, -0.18)
		local aba = Vector3.new(0.12 * lado, 0.07, -0.12)
		triangulo(pasta, g, base, aba, meio, tom(c, 0.45))
		triangulo(pasta, g, aba, ponta, meio, c)
	end
	return g
end

-- EFEITO ----------------------------------------------------------------
local CapturaRara = {}

function CapturaRara.tocar(personagem: Model, opcoes: Opcoes?)
	local op: Opcoes = opcoes or {}
	local raiz = personagem and personagem:FindFirstChild("HumanoidRootPart") :: BasePart?
	local camera = workspace.CurrentCamera
	if not raiz or (camera and (camera.CFrame.Position - raiz.Position).Magnitude > DISTANCIA_MAXIMA) then
		if op.aoSoltar then
			task.spawn(op.aoSoltar)
		end
		return
	end

	local cor = op.cor or COR_PADRAO
	local rng = Random.new()
	local pasta = Instance.new("Folder")
	pasta.Name = "CapturaRara"
	pasta.Parent = workspace

	local origem = op.origem or raiz.CFrame:PointToWorldSpace(Vector3.new(0, -0.5, -2.5))
	local parametros = RaycastParams.new()
	parametros.FilterType = Enum.RaycastFilterType.Exclude
	parametros.FilterDescendantsInstances = { personagem, pasta }
	local batida = workspace:Raycast(raiz.Position, Vector3.new(0, -30, 0), parametros)
	local chao = if batida then batida.Position.Y else raiz.Position.Y - 3

	local t = 0
	local soltou = false
	local lascas, rastros = {}, {}

	local penas = {}
	local function novaPena(grande: boolean, i: number, total: number)
		local f = (i - 0.5) / total
		local corPena = tom(cor, rng:NextNumber(-0.3, 0.3))
		local ang = rng:NextNumber(0, math.pi * 2)
		table.insert(penas, {
			grupo = if grande then criarPena(pasta, corPena) else criarPenaPequena(pasta, corPena),
			atraso = f * 0.35 + (if grande then 0 else 0.1),
			-- o ângulo áureo espalha as penas sem formar fileiras
			angulo = i * 2.39996,
			sentido = if grande then -1 else 1,
			nivel = f,
			altura = -2 + 4.3 * f,
			raio = (if grande then RAIO * 1.08 else RAIO * 0.78) * rng:NextNumber(0.9, 1.1),
			ritmo = (if grande then 1 else 1.25) * rng:NextNumber(0.9, 1.12),
			fase = rng:NextNumber(0, 6.28),
			escala = TAMANHO * (if grande then rng:NextNumber(0.85, 1.15) else rng:NextNumber(0.55, 0.8)),
			queda = if grande then rng:NextNumber(2.1, 2.7) else rng:NextNumber(1.6, 2.3),
			estouro = Vector3.new(cos(ang) * 1.9, rng:NextNumber(0.6, 2.2), sin(ang) * 1.9),
			rastro = grande and i % 3 == 0,
			proximoRisco = 0,
			ultima = nil :: Vector3?,
			cf = CFrame.identity,
			impulso = Vector3.zero,
			sumiu = false,
		})
	end
	for i = 1, PENAS_GRANDES do
		novaPena(true, i, PENAS_GRANDES)
	end
	for i = 1, PENAS_PEQUENAS do
		novaPena(false, i, PENAS_PEQUENAS)
	end

	local function soltarLascas(pos: Vector3, quantas: number, forca: number)
		for i = 1, quantas do
			local ang = (i + rng:NextNumber(-0.3, 0.3)) / quantas * math.pi * 2
			local g: Grupo = {}
			local s = rng:NextNumber(0.14, 0.26)
			novaPeca(pasta, g, "WedgePart", Vector3.new(s * 0.6, s, s), CFrame.identity, tom(cor, rng:NextNumber(0.2, 0.75)))
			table.insert(lascas, {
				grupo = g,
				nasceu = t,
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

	-- Posição de uma pena no redemoinho, num instante qualquer.
	local function noGiro(p, quando: number): Vector3
		local vida = math.max(quando - p.atraso, 0)
		local chegada = clamp(vida / T_CHEGAR, 0, 1)
		local chegou = suave(0, 1, chegada)
		local apertar = suave(T_SUBIR, T_SOLTAR, quando)
		local ang = p.angulo + p.sentido * (vida * VELOCIDADE * p.ritmo + apertar * 4.5)
		local onda = 0.35 * sin(quando * 3.4 - p.nivel * 5) * (1 - apertar)
		local raio = p.raio * (1 - 0.45 * apertar) + onda
		local y = p.altura
			+ 0.22 * sin(vida * 2.9 + p.fase) -- sobe e desce
			+ 0.3 * sin(ang) * p.sentido -- anéis inclinados para lados opostos
		-- na coluna, todas sobem para perto e acima da cabeça
		y += (1.1 + p.nivel * 2 - y) * apertar
		local alvo = (raiz :: BasePart).Position + Vector3.new(cos(ang) * raio, math.max(y, -2.6), sin(ang) * raio)
		-- na captura estoura para fora e só depois é puxada para o jogador
		return origem:Lerp(alvo, chegou) + p.estouro * sin(chegada ^ 0.6 * math.pi)
	end

	local function girando()
		for _, p in penas do
			local vida = t - p.atraso
			local pos = noGiro(p, t)
			local dir = noGiro(p, t + 0.04) - pos
			if dir.Magnitude < 1e-4 then
				dir = Vector3.new(0, 0, -1)
			end
			-- o cabo vai na frente e a pena treme e rola com o vento
			local cf = CFrame.lookAt(pos, pos - dir)
				* CFrame.Angles(
					rad(16) * sin(vida * 5.2 + p.fase),
					rad(20) * sin(vida * 3.7 + p.fase * 2),
					rad(40) + rad(38) * sin(vida * 2.6 + p.fase)
				)
			local nascer = suave(0, 0.25, vida)
			mover(p.grupo, cf, math.max(nascer, 0.03) * p.escala, vida < 0.4)
			p.impulso = dir / 0.04
			p.cf = cf

			if p.rastro and vida > 0.3 and t >= p.proximoRisco then
				p.proximoRisco = t + 0.035
				local antes = p.ultima
				p.ultima = pos
				if antes and (pos - antes).Magnitude > 0.02 then
					local comprimento = (pos - antes).Magnitude * 1.1
					local g: Grupo = {}
					novaPeca(pasta, g, "Part", Vector3.new(0.04, 0.04, comprimento), CFrame.identity, tom(cor, 0.7))
					table.insert(rastros, {
						part = g[1].part,
						cf = CFrame.lookAt((antes + pos) / 2, pos),
						comprimento = comprimento,
						nasceu = t,
					})
				end
			end
		end
	end

	local function caindo()
		for _, p in penas do
			local vida = t - T_SOLTAR - p.atraso * 0.5
			if p.sumiu then
				continue
			end
			if vida >= VIDA_QUEDA then
				p.sumiu = true
				for _, peca in p.grupo do
					peca.part:Destroy()
				end
				continue
			end
			vida = math.max(vida, 0)
			local corrido = t - T_SOLTAR
			-- segue no embalo do giro, freada pelo ar, e cai balançando como folha
			local solta = suave(0.1, 0.8, vida)
			local ang = p.fase + vida * 4.4
			local p0 = p.cf.Position
			local pos = p0
				+ p.impulso * ((1 - exp(-3.2 * corrido)) / 3.2)
				+ Vector3.new(cos(p.fase), 0, sin(p.fase)) * (0.4 * (sin(ang) - sin(p.fase)) * solta)
			local y = math.max(pos.Y - p.queda * (vida - (1 - exp(-3 * vida)) / 3), chao + 0.06)
			local noAr = clamp((y - chao - 0.06) / 0.5, 0, 1)
			local queda = CFrame.Angles(0, p.fase + corrido * 1.1, 0)
				* CFrame.Angles(rad(18) * sin(ang * 0.7) * noAr, 0, rad(42) * cos(ang) * noAr)
			local rot = p.cf.Rotation:Lerp(queda, suave(0, 0.6, corrido))
			mover(p.grupo, rot + Vector3.new(pos.X, y, pos.Z), p.escala, false)
			local some = suave(VIDA_QUEDA - 0.5, VIDA_QUEDA, vida)
			if some > 0 then
				for _, peca in p.grupo do
					peca.part.Transparency = some
				end
			end
		end
	end

	local function detalhes()
		for i = #rastros, 1, -1 do
			local r = rastros[i]
			local vida = (t - r.nasceu) / VIDA_RASTRO
			if vida >= 1 then
				r.part:Destroy()
				table.remove(rastros, i)
			else
				local w = 0.04 * (1 - vida)
				r.part.Size = Vector3.new(w, w, r.comprimento)
				r.part.Transparency = 0.2 + 0.6 * vida
				table.insert(partes, r.part)
				table.insert(cframes, r.cf)
			end
		end
		for i = #lascas, 1, -1 do
			local l = lascas[i]
			local vida = t - l.nasceu
			if vida >= VIDA_LASCA then
				l.grupo[1].part:Destroy()
				table.remove(lascas, i)
			else
				local pos = l.pos + l.impulso * ((1 - exp(-6 * vida)) / 3) - Vector3.new(0, 3 * vida * vida, 0)
				local cf = CFrame.new(pos) * CFrame.Angles(vida * l.giro, vida * l.giro * 0.7, 0)
				mover(l.grupo, cf, math.max(1 - (vida / VIDA_LASCA) ^ 2, 0.05), true)
			end
		end
	end

	local conexao: RBXScriptConnection
	local function quadro(dt: number)
		t += dt
		if not raiz:IsDescendantOf(workspace) or t >= T_SOLTAR + VIDA_QUEDA + 0.3 then
			conexao:Disconnect()
			pasta:Destroy()
			if not soltou and op.aoSoltar then
				task.spawn(op.aoSoltar)
			end
			return
		end
		table.clear(partes)
		table.clear(cframes)
		if t < T_SOLTAR then
			girando()
		else
			if not soltou then
				soltou = true
				local centro = raiz.Position
				for _, p in penas do
					local fora = p.cf.Position - centro
					fora = Vector3.new(fora.X, 0, fora.Z)
					fora = if fora.Magnitude > 0.01 then fora.Unit else Vector3.new(1, 0, 0)
					-- abre para fora e para cima, guardando um pouco do giro
					p.impulso = fora * (FORCA_ESTOURO * rng:NextNumber(0.65, 1.15))
						+ p.impulso * 0.2
						+ Vector3.new(0, rng:NextNumber(1.5, 4.5), 0)
				end
				soltarLascas(centro + Vector3.new(0, 2.6, 0), 12, 6)
				if op.aoSoltar then
					task.spawn(op.aoSoltar)
				end
			end
			caindo()
		end
		detalhes()
		workspace:BulkMoveTo(partes, cframes, Enum.BulkMoveMode.FireCFrameChanged)
	end

	soltarLascas(origem, 10, 5)
	conexao = RunService.PreRender:Connect(quadro)
	quadro(1 / 240) -- posiciona tudo antes do primeiro quadro aparecer
end

return CapturaRara
