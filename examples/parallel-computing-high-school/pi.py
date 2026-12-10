import random

random.seed(42)
n = 10000
inside = 0

for i in range(n):
    x = random.random()
    y = random.random()
    if x*x + y*y <= 1:
        inside += 1

print(4 * inside / n)
