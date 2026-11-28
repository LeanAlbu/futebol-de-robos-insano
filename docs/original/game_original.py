import pygame
import math

# Inicialização do Pygame
pygame.init()

# Configurações da tela e do campo
LARGURA, ALTURA = 900, 600
TELA = pygame.display.set_mode((LARGURA, ALTURA))
pygame.display.set_caption("Simulação de Robô e Bola - Pygame")

# Cores
VERDE_GRAMA = (34, 139, 34)
VERDE_ESCURO = (28, 120, 28)
BRANCO = (255, 255, 255)
AZUL_ROBO = (30, 144, 255)
AMARELO_FRENTE = (255, 215, 0)
LARANJA_BOLA = (255, 140, 0)
PRETO = (0, 0, 0)

# Classe do Robô
class Robo:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.raio = 22
        self.angulo = 0  # Em graus
        self.velocidade = 0
        self.vel_max = 5
        self.vel_rotacao = 4

    def atualizar(self, teclas):
        # Rotação (Setas Esquerda/Direita ou A/D)
        if teclas[pygame.K_LEFT] or teclas[pygame.K_a]:
            self.angulo -= self.vel_rotacao
        if teclas[pygame.K_RIGHT] or teclas[pygame.K_d]:
            self.angulo += self.vel_rotacao

        # Movimento para frente/trás (Setas Cima/Baixo ou W/S)
        if teclas[pygame.K_UP] or teclas[pygame.K_w]:
            self.velocidade = self.vel_max
        elif teclas[pygame.K_DOWN] or teclas[pygame.K_s]:
            self.velocidade = -self.vel_max * 0.6
        else:
            self.velocidade *= 0.85  # Atrito/desaceleração suave

        # Calcula deslocamento baseado no ângulo
        rad = math.radians(self.angulo)
        self.x += math.cos(rad) * self.velocidade
        self.y += math.sin(rad) * self.velocidade

        # Mantém o robô dentro dos limites do campo
        margem = 40 + self.raio
        self.x = max(margem, min(LARGURA - margem, self.x))
        self.y = max(margem, min(ALTURA - margem, self.y))

    def desenhar(self, tela):
        # Corpo do robô
        pygame.draw.circle(tela, AZUL_ROBO, (int(self.x), int(self.y)), self.raio)
        pygame.draw.circle(tela, PRETO, (int(self.x), int(self.y)), self.raio, 2)

        # Indicador de frente (direção para onde o robô aponta)
        rad = math.radians(self.angulo)
        frente_x = self.x + math.cos(rad) * (self.raio - 4)
        frente_y = self.y + math.sin(rad) * (self.raio - 4)
        pygame.draw.circle(tela, AMARELO_FRENTE, (int(frente_x), int(frente_y)), 6)


# Classe da Bola
class Bola:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.raio = 12
        self.vx = 0
        self.vy = 0
        self.atrito = 0.985

    def atualizar(self):
        self.x += self.vx
        self.y += self.vy

        # Desaceleração gradual (atrito da grama)
        self.vx *= self.atrito
        self.vy *= self.atrito

        if abs(self.vx) < 0.05:
            self.vx = 0
        if abs(self.vy) < 0.05:
            self.vy = 0

        # Colisão com as bordas do campo (rebote)
        margem = 40 + self.raio
        if self.x <= margem:
            self.x = margem
            self.vx *= -0.8
        elif self.x >= LARGURA - margem:
            self.x = LARGURA - margem
            self.vx *= -0.8

        if self.y <= margem:
            self.y = margem
            self.vy *= -0.8
        elif self.y >= ALTURA - margem:
            self.y = ALTURA - margem
            self.vy *= -0.8

    def desenhar(self, tela):
        pygame.draw.circle(tela, LARANJA_BOLA, (int(self.x), int(self.y)), self.raio)
        pygame.draw.circle(tela, PRETO, (int(self.x), int(self.y)), self.raio, 2)


def desenhar_campo(tela):
    tela.fill(VERDE_ESCURO)
    # Gramado interno
    pygame.draw.rect(tela, VERDE_GRAMA, (40, 40, LARGURA - 80, ALTURA - 80))
    # Linhas externas
    pygame.draw.rect(tela, BRANCO, (40, 40, LARGURA - 80, ALTURA - 80), 3)
    # Linha do meio-campo
    pygame.draw.line(tela, BRANCO, (LARGURA // 2, 40), (LARGURA // 2, ALTURA - 40), 3)
    # Círculo central
    pygame.draw.circle(tela, BRANCO, (LARGURA // 2, ALTURA // 2), 70, 3)
    pygame.draw.circle(tela, BRANCO, (LARGURA // 2, ALTURA // 2), 5)
    # Áreas dos gols (esquerda e direita)
    pygame.draw.rect(tela, BRANCO, (40, ALTURA // 2 - 110, 100, 220), 3)
    pygame.draw.rect(tela, BRANCO, (LARGURA - 140, ALTURA // 2 - 110, 100, 220), 3)
    # Gols
    pygame.draw.rect(tela, BRANCO, (20, ALTURA // 2 - 60, 20, 120), 3)
    pygame.draw.rect(tela, BRANCO, (LARGURA - 40, ALTURA // 2 - 60, 20, 120), 3)


def verificar_colisao_e_chute(robo, bola, chutar):
    dx = bola.x - robo.x
    dy = bola.y - robo.y
    distancia = math.hypot(dx, dy)
    soma_raios = robo.raio + bola.raio

    if distancia < soma_raios and distancia > 0:
        # Normaliza o vetor de colisão
        nx = dx / distancia
        ny = dy / distancia

        # Separa o robô e a bola para não sobrepor
        sobreposicao = soma_raios - distancia
        bola.x += nx * sobreposicao
        bola.y += ny * sobreposicao

        # Transfere impulso (drible ou chute forte com ESPAÇO)
        forca = 14 if chutar else max(abs(robo.velocidade) * 1.4, 2.5)
        bola.vx = nx * forca
        bola.vy = ny * forca


def main():
    relogio = pygame.time.Clock()
    robo = Robo(LARGURA // 4, ALTURA // 2)
    bola = Bola(LARGURA // 2, ALTURA // 2)
    fonte = pygame.font.SysFont("Arial", 18, bold=True)

    rodando = True
    while rodando:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                rodando = False
            # Tecla R reseta a posição da bola e do robô
            if evento.type == pygame.KEYDOWN and evento.key == pygame.K_r:
                robo = Robo(LARGURA // 4, ALTURA // 2)
                bola = Bola(LARGURA // 2, ALTURA // 2)

        teclas = pygame.key.get_pressed()
        chutar = teclas[pygame.K_SPACE]

        robo.atualizar(teclas)
        verificar_colisao_e_chute(robo, bola, chutar)
        bola.atualizar()

        # Renderização
        desenhar_campo(TELA)
        bola.desenhar(TELA)
        robo.desenhar(TELA)

        # HUD simples com controles
        texto_controles = fonte.render(
            "Controles: Setas ou WASD = Mover | Espaço (ao tocar na bola) = Chutar | R = Resetar",
            True,
            BRANCO,
        )
        TELA.blit(texto_controles, (45, 10))

        pygame.display.flip()
        relogio.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()