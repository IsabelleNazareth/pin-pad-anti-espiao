import time
from camera import *

nome = iniciar_gravacao()

for i in range(200):
    gravar_frame()
    time.sleep(0.05)

parar_gravacao()

print(nome)
