--!strict
--[[
	CapturaRara  (ModuleScript)  ->  ReplicatedStorage

	Animação de captura de pássaro raro: penas low poly em volta do jogador.
	1. As penas estouram no ponto da captura e são puxadas para o jogador.
	2. Três anéis giram, um no sentido contrário, com uma onda passando por eles.
	3. O redemoinho aperta, acelera e sobe em coluna acima da cabeça.
	4. Estoura no alto, e as penas caem balançando como folhas e somem.

	PRECISA das penas do Blender: importe Penas.glb no Studio (Import 3D) e
	deixe o modelo "Penas" em ReplicatedStorage, com as MeshParts PenaGrande,
	PenaMedia e Penugem dentro. Cada pena é uma peça só.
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

local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

-- AJUSTES ---------------------------------------------------------------
-- quantidade, comprimento em studs, distância (x RAIO), sentido do giro, ritmo e queda de cada tipo
local TIPOS = {
	{ nome = "PenaGrande", quantas = 36, comprimento = 1.5, raio = 1.1, sentido = -1, ritmo = 1, queda = 2.4 },
	{ nome = "PenaMedia", quantas = 44, comprimento = 0.95, raio = 0.82, sentido = 1, ritmo = 1.2, queda = 2.1 },
	{ nome = "Penugem", quantas = 50, comprimento = 0.5, raio = 1.3, sentido = -1, ritmo = 0.75, queda = 1.5 },
}
local PONTA_INVERTIDA = false -- mude para true se as penas voarem de trás para a frente
local TAMANHO = 1 -- multiplica o tamanho de todas as penas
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

-- Copia a malha do Blender já no comprimento pedido, não importa a unidade da importação.
local function criarPena(pasta: Instance, modelo: MeshPart, comprimento: number, cor: Color3): Grupo
	local p = modelo:Clone()
	p.Anchored = true
	p.CanCollide = false
	p.CanTouch = false
	p.CanQuery = false
	p.CastShadow = false
	p.Color = cor
	local s = modelo.Size
	local size = s * (comprimento / math.max(s.X, s.Y, s.Z))
	p.Size = size
	p.Parent = pasta
	local giro = if PONTA_INVERTIDA then CFrame.Angles(0, math.pi, 0) else CFrame.identity
	return { { part = p, offset = giro, size = size } }
end

-- EFEITO ----------------------------------------------------------------
local CapturaRara = {}

function CapturaRara.tocar(personagem: Model, opcoes: Opcoes?)
	local op: Opcoes = opcoes or {}
	local raiz = personagem and personagem:FindFirstChild("HumanoidRootPart") :: BasePart?
	local camera = workspace.CurrentCamera
	local modelos = ReplicatedStorage:FindFirstChild("Penas")
	if not modelos then
		warn("[CapturaRara] Falta o modelo Penas em ReplicatedStorage (importe o Penas.glb).")
	end
	if not modelos or not raiz or (camera and (camera.CFrame.Position - raiz.Position).Magnitude > DISTANCIA_MAXIMA) then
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
	for _, tipo in TIPOS do
		local modelo = modelos:FindFirstChild(tipo.nome, true)
		if not modelo or not modelo:IsA("MeshPart") then
			warn("[CapturaRara] Não achei a MeshPart " .. tipo.nome .. " dentro de Penas.")
			continue
		end
		for i = 1, tipo.quantas do
			local f = (i - 0.5) / tipo.quantas
			local ang = rng:NextNumber(0, math.pi * 2)
			table.insert(penas, {
				-- a malha escurece a cor na ponta, então a cor entra um pouco mais clara
				grupo = criarPena(pasta, modelo, tipo.comprimento, tom(cor, rng:NextNumber(-0.15, 0.4))),
				atraso = rng:NextNumber(0, 0.4),
				-- o ângulo áureo espalha as penas sem formar fileiras
				angulo = i * 2.39996,
				sentido = tipo.sentido,
				nivel = f,
				altura = -2 + 4.3 * f,
				raio = RAIO * tipo.raio * rng:NextNumber(0.85, 1.15),
				ritmo = tipo.ritmo * rng:NextNumber(0.9, 1.12),
				fase = rng:NextNumber(0, 6.28),
				escala = TAMANHO * rng:NextNumber(0.75, 1.15),
				queda = tipo.queda * rng:NextNumber(0.85, 1.15),
				estouro = Vector3.new(cos(ang) * 1.9, rng:NextNumber(0.6, 2.2), sin(ang) * 1.9),
				rastro = tipo.nome == "PenaGrande" and i % 6 == 0,
				proximoRisco = 0,
				ultima = nil :: Vector3?,
				cf = CFrame.identity,
				impulso = Vector3.zero,
				sumiu = false,
			})
		end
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
