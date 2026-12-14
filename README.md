# SMART LAB V5.0 | Proyecto TUM
Sistema individual de diseño paramétrico y simulación de un laboratorio informático.
Autor: Styven Velásquez.

## Ejecutar en Windows
```powershell
py -m pip install -r requirements.txt
py smart_lab.py
```
El botón **Generar diseño y simular** guarda la configuración y genera un plano DXF,
una tabla FIFO, la evolución de la cola, un resumen JSON y gráficos PNG. El botón **Iniciar animación**
muestra un reloj continuo, estudiantes en movimiento sobre el plano, ocupación mediante un gauge y gráfico en vivo de estilo ggplot (Matplotlib). La velocidad es ajustable: 1 min/s, 5 min/s, 15 min/s o tiempo real. Los desplazamientos son esquemáticos y no alteran los tiempos FIFO. El archivo resultados/graficos.png incluye también una comparación de capacidades. El botón Gráficos abre ese informe visual.

## Integración de las cuatro unidades
- Python: interfaz y lógica central; una sola fuente de código.
- AutoCAD: abrir `resultados/laboratorio.dxf` con AutoCAD 2027. Cerrar y volver a abrir
  el dibujo tras regenerarlo. Plano conceptual 2D de 10 x 8 m, en milímetros.
- Simulación: modelo FIFO, llegadas simultáneas, duración fija, equipos idénticos.
  Los datos de la interfaz, el DXF y los resultados proceden de la misma configuración.
- GitHub: publicar la carpeta como repositorio. Cada push o pull request activa CI,
  que ejecuta las pruebas, regenera el DXF y los resultados y los publica como artefacto.
  Los cambios locales no se suben sin un commit y push.

## Pruebas y modo sin interfaz
```powershell
py smart_lab.py --pruebas
py smart_lab.py --generar
```
El modelo es académico, no un diseño constructivo ni datos de un laboratorio real. Los colores animados se muestran en Python; AutoCAD recibe geometría DXF, no una conexión en vivo. No se utiliza un simulador externo.
