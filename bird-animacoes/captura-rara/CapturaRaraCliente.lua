-- LocalScript -> StarterPlayer > StarterPlayerScripts
-- Recebe o aviso do servidor e toca a animação na tela de todos.
-- No Studio, a tecla K toca um teste no seu personagem.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

local CapturaRara = require(ReplicatedStorage:WaitForChild("CapturaRara"))

if RunService:IsStudio() then
	UserInputService.InputBegan:Connect(function(input, digitando)
		if not digitando and input.KeyCode == Enum.KeyCode.K and Players.LocalPlayer.Character then
			CapturaRara.tocar(Players.LocalPlayer.Character)
		end
	end)
end

-- No servidor, quando a captura rara for confirmada:
--   ReplicatedStorage.CapturaRaraEvento:FireAllClients(player.Character, {
--       cor = Color3.fromRGB(214, 48, 74), -- cor do pássaro capturado
--       origem = posicaoDoPassaro,         -- Vector3 (opcional)
--   })
local evento = ReplicatedStorage:WaitForChild("CapturaRaraEvento") -- RemoteEvent
evento.OnClientEvent:Connect(function(personagem, opcoes)
	if personagem then
		CapturaRara.tocar(personagem, opcoes)
	end
end)
