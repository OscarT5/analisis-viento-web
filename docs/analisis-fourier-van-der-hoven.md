# Análisis de Fourier y espectro de Van der Hoven

Este documento describe cómo se procesa el modo **Fourier / Van der Hoven** de
Turbulencia Web.

## 1. Datos de entrada

El archivo Excel debe contener tres columnas numéricas:

| Columna | Componente |
| --- | --- |
| Primera | `U` |
| Segunda | `V` |
| Tercera | `W` |

La aplicación interpreta los datos a una frecuencia de muestreo constante de:

```text
fs = 10 muestras/segundo
dt = 1/fs = 0.1 segundos
```

El usuario puede analizar una componente individual o construir un escalar a
partir de varias componentes:

```text
U              si se selecciona U
V              si se selecciona V
W              si se selecciona W
sqrt(U² + V²)  si se seleccionan U y V
sqrt(U² + V² + W²) si se seleccionan U, V y W
```

El cálculo principal está implementado en
`backend/app/services.py`, en la función `spectrum_analysis`.

## 2. Preparación de la señal

Sea `x[n]` la señal seleccionada y `N` el número de muestras.

Primero se elimina el promedio:

```text
media = (1/N) · sum(x[n])
y[n] = x[n] - media
```

Esto evita que la velocidad media aparezca como una componente dominante en
`0 Hz`. El objetivo del espectro es estudiar las fluctuaciones, no la magnitud
promedio del viento.

## 3. Ventana de Hann

La señal centrada se multiplica por una ventana de Hann:

```text
w[n] = 0.5 · (1 - cos(2πn/(N-1)))
z[n] = y[n] · w[n]
```

En código:

```python
windowed = centered * np.hanning(len(centered))
transform = np.fft.rfft(windowed)
```

La ventana reduce las fugas espectrales producidas por analizar un fragmento
finito de una señal que no necesariamente comienza y termina en el mismo
estado.

## 4. Transformada rápida de Fourier

La FFT transforma la señal del dominio del tiempo al dominio de la frecuencia:

```text
X[k] = FFT(z[n])
```

Como la entrada es real, se utiliza `rfft`, que devuelve únicamente las
frecuencias no negativas.

Las frecuencias se calculan con:

```text
f[k] = k · fs/N
```

La resolución frecuencial es:

```text
Δf = fs/N
```

Por ejemplo, con 6000 muestras a 10 Hz:

```text
Δf = 10/6000 = 0.001667 Hz
```

La frecuencia máxima representable es la frecuencia de Nyquist:

```text
fmax = fs/2 = 5 Hz
```

## 5. Densidad espectral de potencia

La potencia se calcula a partir de la magnitud cuadrática de la FFT:

```text
PSD[k] = |X[k]|² / (fs · sum(w[n]²))
```

La normalización considera la energía de la ventana de Hann. Un valor alto de
PSD indica que la señal contiene mucha energía alrededor de esa frecuencia.

La gráfica superior utiliza:

- **Eje horizontal:** frecuencia en Hz.
- **Eje vertical:** densidad espectral de potencia.
- **Escala:** logarítmica en ambos ejes.

Internamente el backend conserva inicialmente el período `1/f`; el frontend lo
convierte a frecuencia mediante:

```text
f = 1/período
```

La frecuencia cero se excluye antes de realizar esta conversión porque no es
posible calcular `1/0` y porque representa la componente media eliminada.

## 6. Bandas de Van der Hoven

Para separar escalas temporales se usa una FFT sin ventana sobre la señal
centrada:

```python
raw_transform = np.fft.rfft(centered)
```

Cada banda se define mediante su período equivalente:

| Banda | Período | Frecuencia |
| --- | --- | --- |
| Escala micro | hasta 10 minutos | `f >= 1/600 Hz` |
| Brecha de Van der Hoven | 10 minutos a 2 horas | `1/7200 <= f < 1/600 Hz` |
| Escala macro | más de 2 horas | `0 < f < 1/7200 Hz` |

Estas bandas se implementan con máscaras booleanas sobre las frecuencias.

## 7. Reconstrucción temporal por banda

Para cada banda se conservan únicamente los coeficientes FFT que pertenecen a
ella:

```text
Xbanda[k] = X[k]       si f[k] pertenece a la banda
Xbanda[k] = 0          en otro caso
```

Después se aplica la transformada inversa:

```text
xbanda[n] = IFFT(Xbanda[k])
```

La gráfica inferior muestra estas reconstrucciones:

- **Eje horizontal:** tiempo desde el inicio de la medición, en segundos.
- **Eje vertical:** valor de la señal reconstruida.

La reconstrucción permite observar qué variaciones rápidas, intermedias o
lentas contribuyen a la señal original.

## 8. Interpretación física

El análisis responde dos preguntas diferentes:

### Espectro de Fourier

¿En qué frecuencias se concentra la energía de las fluctuaciones?

Un pico en `0.5 Hz`, por ejemplo, corresponde a una oscilación aproximada de:

```text
T = 1/f = 1/0.5 = 2 segundos
```

### Van der Hoven

¿Qué escala temporal domina el comportamiento?

- La escala micro representa ráfagas y turbulencia rápida.
- La brecha representa variaciones intermedias.
- La escala macro representa cambios lentos del flujo y del ambiente.

## 9. Parámetros que no aplican al espectro

Las ventanas `1, 30, 60, 300 y 600 segundos` se utilizan para calcular el
índice de turbulencia por bloques. No controlan la FFT ni las bandas de Van der
Hoven, por lo que se ocultan en la interfaz cuando se selecciona Fourier /
Van der Hoven.

El parámetro **Promedio** pertenece al modo de recurrencia. Sirve para agrupar
y suavizar datos antes de comparar desfases; no se utiliza en el cálculo
espectral.

## 10. Duración mínima y resolución

La duración del archivo condiciona qué escalas pueden observarse:

```text
duración = N/fs
```

Con 10 minutos de datos:

- La escala micro puede analizarse razonablemente.
- La brecha solo se observa parcialmente.
- La escala macro, definida para períodos mayores de 2 horas, no tiene
  suficiente información.

Para estudiar de forma confiable la brecha y la escala macro se necesitan
registros de varias horas o días.

Además, una señal debe tener al menos cuatro muestras para activar el cálculo
espectral. En la práctica, se recomienda una duración mucho mayor.

## 11. Flujo completo

```text
Excel U/V/W
    ↓
Selección de componente o vector
    ↓
Eliminación de la media
    ↓
Ventana de Hann
    ↓
FFT positiva
    ↓
PSD contra frecuencia
    ↓
Máscaras micro / brecha / macro
    ↓
IFFT de cada banda
    ↓
Gráficas y persistencia en PostgreSQL
```

Los resultados se almacenan en `analysis_spectra` y se consultan junto con el
análisis guardado. La migración correspondiente es:

```text
backend/alembic/versions/012_add_analysis_spectra.py
```
