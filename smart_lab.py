"""SMART LAB: diseño CAD y simulación a partir de una configuración común."""
import argparse
import csv
import json
from pathlib import Path
try:
    import ezdxf
    import matplotlib
except ImportError:
    raise SystemExit("Instala la biblioteca con: py -m pip install ezdxf==1.4.4 matplotlib")

BASE = Path(__file__).resolve().parent
CONFIG = BASE / 'configuracion.json'
OUT = BASE / 'resultados'
DEFAULT = {'computadoras': 10, 'estudiantes': 25, 'minutos': 15}


def preparar_proyecto():
    """Crea archivos de soporte automáticamente, sin sobrescribir los existentes."""
    archivos = {
        'requirements.txt': 'ezdxf==1.4.4\nmatplotlib>=3.10,<4\n',
        '.gitignore': '__pycache__/\n.venv/\n*.pyc\n',
        'README.md': """# SMART LAB V5.0 | Proyecto TUM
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
""",
        '.github/workflows/ci.yml': """name: SMART LAB - Integracion continua
on: [push, pull_request, workflow_dispatch]
permissions:
  contents: read
jobs:
  validar-y-generar:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: python -m pip install -r requirements.txt
      - run: python smart_lab.py --pruebas
      - run: python smart_lab.py --generar
      - uses: actions/upload-artifact@v4
        with:
          name: smart-lab-resultados
          path: resultados/
""",
    }
    for nombre, contenido in archivos.items():
        ruta = BASE / nombre
        if not ruta.exists():
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(contenido, encoding='utf-8')
    if not CONFIG.exists():
        CONFIG.write_text(json.dumps(DEFAULT, indent=2)+'\n', encoding='utf-8')


def pruebas():
    import unittest
    import tempfile
    class Pruebas(unittest.TestCase):
        def test_fifo(self):
            r=indicadores(5,simular(5,20,15))
            self.assertEqual(r['espera_promedio_min'],22.5)
            self.assertEqual(r['tiempo_total_min'],60)
        def test_ocupacion(self):
            serie=estados(10,simular(10,25,15))
            self.assertEqual([e['ocupados'] for e in serie],[10,10,5,0])
            self.assertEqual(serie[-1]['finalizados'],25)
        def test_dxf_y_exportacion(self):
            with tempfile.TemporaryDirectory() as tmp:
                destino=Path(tmp)
                generar(7,19,15,destino,guardar=False)
                doc=ezdxf.readfile(destino/'laboratorio.dxf')
                self.assertFalse(doc.audit().errors)
                self.assertEqual(len([e for e in doc.modelspace().query('TEXT') if e.dxf.text.startswith('PC-')]),7)
                with (destino/'simulacion.csv').open(encoding='utf-8') as f:
                    self.assertEqual(len(list(csv.DictReader(f))),19)
                self.assertTrue((destino/'evolucion.csv').exists())
                self.assertGreater((destino/'graficos.png').stat().st_size,1000)
        def test_reloj(self):
            filas=simular(5,12,15)
            self.assertEqual(estado_en(5,filas,14.9)['ocupados'],5)
            self.assertEqual(estado_en(5,filas,15)['finalizados'],5)
            self.assertEqual(estado_en(5,filas,30)['ocupados'],2)
            self.assertEqual(estado_en(5,filas,45)['finalizados'],12)
        def test_limites(self):
            with self.assertRaises(ValueError): validar(0,20,15)
    resultado=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Pruebas))
    if not resultado.wasSuccessful(): raise SystemExit(1)



def validar(n, estudiantes, minutos):
    if not 1 <= n <= 20 or not 1 <= estudiantes <= 500 or not 1 <= minutos <= 240:
        raise ValueError('Usa 1–20 computadoras, 1–500 estudiantes y 1–240 minutos.')


def posiciones(n):
    return [(900 + (i % 5)*1700, 5600 - (i//5)*1400) for i in range(n)]


def simular(n, estudiantes, minutos):
    # Cola FIFO: todos llegan en t=0 y cada sesión dura lo mismo.
    return [{'estudiante': i+1, 'pc': i%n+1, 'inicio_min': (i//n)*minutos,
             'fin_min': (i//n+1)*minutos} for i in range(estudiantes)]


def indicadores(n, filas):
    e = len(filas)
    return {'inmediatos': min(e,n), 'espera_inicial': max(e-n,0),
            'ocupacion_inicial_pct': round(min(e,n)/n*100,1),
            'espera_promedio_min': round(sum(f['inicio_min'] for f in filas)/e,2),
            'tiempo_total_min': max(f['fin_min'] for f in filas)}


def generar_dxf(n, destino):
    doc = ezdxf.new('R2010')
    doc.units = 4  # milímetros
    m = doc.modelspace()
    for nombre, color in [('MUROS',7),('MOBILIARIO',8),('EQUIPOS',4),('TEXTOS',7),('COTAS',3)]:
        doc.layers.new(nombre, dxfattribs={'color':color})
    def rect(x,y,w,h,layer):
        m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={'layer':layer})
    def texto(s,x,y,h=180,layer='TEXTOS'):
        m.add_text(s,dxfattribs={'height':h,'insert':(x,y),'layer':layer})
    # Aula conceptual de 10 x 8 m, con acceso de 1.2 m.
    m.add_lwpolyline([(0,1600),(0,8000),(10000,8000),(10000,0),(0,0),(0,400)],dxfattribs={'layer':'MUROS'})
    m.add_lwpolyline([(150,1600),(150,7850),(9850,7850),(9850,150),(150,150),(150,400)],dxfattribs={'layer':'MUROS'})
    m.add_line((0,400),(1200,400),dxfattribs={'layer':'MUROS'})
    m.add_arc((0,400),1200,0,90,dxfattribs={'layer':'MUROS'})
    rect(4100,6900,1800,650,'MOBILIARIO'); texto('DOCENTE',4450,7120)
    for i,(x,y) in enumerate(posiciones(n),1):
        rect(x,y,1200,650,'MOBILIARIO')
        rect(x+350,y+250,500,250,'EQUIPOS')
        rect(x+430,y+90,340,90,'EQUIPOS')
        m.add_circle((x+600,y-280),200,dxfattribs={'layer':'MOBILIARIO'})
        texto(f'PC-{i:02}',x+360,y+720,150)
    for p,q in [((0,8400),(10000,8400)),((0,8250),(0,8550)),((10000,8250),(10000,8550)),((10400,0),(10400,8000)),((10250,0),(10550,0)),((10250,8000),(10550,8000))]:
        m.add_line(p,q,dxfattribs={'layer':'COTAS'})
    texto('10.00 m',4500,8500,200,'COTAS'); texto('8.00 m',10500,4000,200,'COTAS')
    texto(f'SMART LAB | {n} estaciones | Planta conceptual',0,-550,240)
    doc.set_modelspace_vport(10500,center=(5200,4200))
    doc.saveas(destino)


def estados(n, filas):
    """Estado FIFO en cada instante de cambio de turno, incluido el final."""
    eventos = sorted({0, *(f['inicio_min'] for f in filas), *(f['fin_min'] for f in filas)})
    return [estado_en(n, filas, t) for t in eventos]


def estado_en(n, filas, t):
    ocupados = sum(f['inicio_min'] <= t < f['fin_min'] for f in filas)
    return {'minuto': t, 'ocupados': ocupados,
            'en_espera': sum(f['inicio_min'] > t for f in filas),
            'finalizados': sum(f['fin_min'] <= t for f in filas),
            'ocupacion_pct': round(100 * ocupados/n, 1)}


def dibujar_serie(ax, serie, actual=None):
    """Gráfico escalonado estilo ggplot: cantidades, no porcentajes."""
    ax.clear()
    xs=[e['minuto'] for e in serie]
    for key, nombre, color in [('en_espera','En espera','#f59e0b'),('ocupados','Ocupados','#0ea5e9'),('finalizados','Atendidos','#10b981')]:
        ys=[e[key] for e in serie]
        ax.step(xs,ys,where='post',label=nombre,color=color,linewidth=2)
        if key=='en_espera': ax.fill_between(xs,ys,step='post',color=color,alpha=.13)
    if actual is not None:
        ax.axvline(actual['minuto'],color='#a855f7',linestyle='--',linewidth=1.5)
    ax.set_xlim(0,max(xs)); ax.set_ylim(0,max(1,serie[-1]['finalizados'])*1.08)
    ax.set_xlabel('Tiempo simulado (min)',fontsize=9); ax.set_ylabel('Estudiantes',fontsize=9)
    ax.tick_params(labelsize=8); ax.legend(loc='upper center',ncol=3,fontsize=8,frameon=False)


def exportar_graficos(n, estudiantes, minutos, serie, destino):
    from matplotlib.figure import Figure
    from matplotlib import style
    with style.context('ggplot'):
        fig=Figure(figsize=(10,6),dpi=150,layout='constrained',facecolor='#f8fafc')
        ax,bx=fig.subplots(2,1)
        fig.suptitle(f'SMART LAB | {n} PC · {estudiantes} estudiantes · {minutos} min/turno',fontsize=16,fontweight='bold')
        dibujar_serie(ax,serie)
        ax.set_title('Evolución de la simulación FIFO',loc='left',fontsize=12)
        opciones=sorted(set([5,10,15,20,n]))
        esperas=[indicadores(k,simular(k,estudiantes,minutos))['espera_promedio_min'] for k in opciones]
        barras=bx.bar([str(k) for k in opciones],esperas,color=['#0ea5e9' if k==n else '#94a3b8' for k in opciones])
        bx.bar_label(barras,fmt='%g',padding=3,fontsize=9)
        bx.set_ylim(0,max(1,max(esperas))*1.23)
        bx.set_title('Comparación de capacidad | menor espera es mejor',loc='left',fontsize=12)
        bx.set_xlabel('Computadoras'); bx.set_ylabel('Espera media (min)')
        fig.savefig(destino,bbox_inches='tight')


def generar(n, estudiantes, minutos, salida=OUT, guardar=True):
    validar(n, estudiantes, minutos)
    salida.mkdir(parents=True,exist_ok=True)
    conf={'computadoras':n,'estudiantes':estudiantes,'minutos':minutos}
    filas=simular(n,estudiantes,minutos)
    resumen=indicadores(n,filas)
    generar_dxf(n,salida/'laboratorio.dxf')
    with (salida/'simulacion.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(filas[0])); w.writeheader(); w.writerows(filas)
    serie = estados(n, filas)
    exportar_graficos(n, estudiantes, minutos, serie, salida/'graficos.png')
    with (salida/'evolucion.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(serie[0])); w.writeheader(); w.writerows(serie)
    (salida/'resumen.json').write_text(json.dumps({**conf,**resumen},indent=2)+'\n',encoding='utf-8')
    if guardar: CONFIG.write_text(json.dumps(conf,indent=2)+'\n',encoding='utf-8')
    return resumen


def abrir(ruta):
    import os,sys,subprocess
    if os.name=='nt': os.startfile(str(ruta))
    elif sys.platform=='darwin': subprocess.Popen(['open',str(ruta)])
    else: subprocess.Popen(['xdg-open',str(ruta)])


def interfaz():
    import tkinter as tk
    from tkinter import ttk, messagebox
    import math, subprocess, time
    root=tk.Tk(); root.title('SMART LAB 5.0 | Proyecto TUM'); root.geometry('1260x780'); root.minsize(1040,690)
    bg='#0b1220'; panel='#141f30'; surface='#101a29'; fg='#edf4ff'; muted='#9eafc5'; accent='#55c6ff'; green='#39e6a0'; amber='#ffbd5b'; red='#ff627d'
    root.configure(bg=bg)
    style=ttk.Style(root); style.theme_use('clam')
    style.configure('TButton',font=('Segoe UI',10,'bold'),padding=7,background='#253e59',foreground=fg,borderwidth=0)
    style.map('TButton',background=[('active','#375878')]); style.configure('Primary.TButton',background='#1769a5')
    style.map('Primary.TButton',background=[('active','#258acb')])
    style.configure('TEntry',fieldbackground='#203047',foreground=fg,insertcolor=fg,padding=6)
    def label(parent,text,size=10,color=fg,bold=False,**kw):
        return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),bg=kw.pop('bg',panel),fg=color,**kw)
    header=tk.Frame(root,bg=bg); header.pack(fill='x',padx=22,pady=(12,4))
    label(header,'SMART LAB',26,accent,True,bg=bg).pack(side='left')
    label(header,'V5.0  |  PROYECTO TUM  •  Styven Velásquez',11,muted,bg=bg).pack(side='right')
    form=tk.Frame(root,bg=bg); form.pack(fill='x',padx=22,pady=(3,8))
    conf=json.loads(CONFIG.read_text(encoding='utf-8')) if CONFIG.exists() else DEFAULT.copy()
    variables=[]
    for k,t in [('computadoras','Computadoras (1–20)'),('estudiantes','Estudiantes'),('minutos','Uso por alumno (min)')]:
        cell=tk.Frame(form,bg=bg); cell.pack(side='left',padx=(0,14))
        label(cell,t,10,muted,bg=bg).pack(anchor='w')
        v=tk.StringVar(value=str(conf[k])); variables.append(v)
        ttk.Entry(cell,textvariable=v,width=12,font=('Segoe UI',12)).pack(anchor='w',pady=3)
    body=tk.Frame(root,bg=bg); body.pack(fill='both',expand=True,padx=22,pady=(0,8))
    body.grid_columnconfigure(0,weight=5); body.grid_columnconfigure(1,weight=4); body.grid_rowconfigure(0,weight=1)
    left=tk.Frame(body,bg=panel); left.grid(row=0,column=0,sticky='nsew',padx=(0,10))
    right=tk.Frame(body,bg=panel); right.grid(row=0,column=1,sticky='nsew')
    label(left,'01 / PLANO CAD PARAMÉTRICO',12,fg,True).pack(anchor='w',padx=14,pady=(10,0))
    legend=tk.Frame(left,bg=panel); legend.pack(fill='x',padx=14)
    label(legend,'● Ocupada',10,amber).pack(side='left',padx=(0,12)); label(legend,'● Libre',10,green).pack(side='left',padx=(0,12)); label(legend,'● Estudiante',10,accent).pack(side='left')
    canvas=tk.Canvas(left,bg=surface,highlightthickness=0,width=510,height=300); canvas.pack(fill='both',expand=True,padx=12,pady=(6,10))
    label(right,'02 / SIMULACIÓN FIFO EN VIVO',12,fg,True).pack(anchor='w',padx=14,pady=(10,0))
    gauge=tk.Canvas(right,bg=panel,highlightthickness=0,height=180,width=280); gauge.pack(fill='x',padx=10)
    live=tk.Frame(right,bg=panel); live.pack(fill='x',padx=12)
    live_labels=[]
    for i,t in enumerate(['Minuto simulado','En espera','Finalizados']):
        live.grid_columnconfigure(i,weight=1)
        cell=tk.Frame(live,bg=surface); cell.grid(row=0,column=i,sticky='ew',padx=3,pady=2)
        label(cell,t,9,muted,bg=surface).pack(pady=(5,0)); l=label(cell,'—',17,accent,True,bg=surface); l.pack(pady=(0,5)); live_labels.append(l)
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib import style
    style.use('ggplot')
    fig=Figure(figsize=(4.5,2.15),dpi=100,layout='constrained',facecolor='#f8fafc')
    ax=fig.add_subplot(111)
    chart=FigureCanvasTkAgg(fig,master=right)
    chart.get_tk_widget().pack(fill='both',expand=True,padx=15,pady=(5,3))
    stats=tk.Frame(right,bg=panel); stats.pack(fill='x',padx=12,pady=(2,10))
    metric_labels=[]
    for i,t in enumerate(['Espera media','Tiempo total','Atención inicial']):
        stats.grid_columnconfigure(i,weight=1)
        cell=tk.Frame(stats,bg=surface); cell.grid(row=0,column=i,sticky='ew',padx=3)
        label(cell,t,9,muted,bg=surface).pack(pady=(5,0)); l=label(cell,'—',14,fg,True,bg=surface); l.pack(pady=(0,5)); metric_labels.append(l)
    chart.get_tk_widget().pack_forget()
    stats.pack_forget(); stats.pack(side='bottom',fill='x',padx=12,pady=(2,10))
    chart.get_tk_widget().pack(fill='both',expand=True,padx=15,pady=(5,3))
    controls=tk.Frame(root,bg=bg); controls.pack(fill='x',padx=22,pady=(0,5))
    status=label(root,'',9,muted,bg=bg,anchor='w'); status.pack(fill='x',padx=22,pady=(0,8))
    # Reserva espacio para los botones y el estado, incluso en ventanas pequeñas.
    body.pack_forget(); controls.pack_forget(); status.pack_forget()
    status.pack(side='bottom',fill='x',padx=22,pady=(0,8))
    controls.pack(side='bottom',fill='x',padx=22,pady=(0,5))
    body.pack(fill='both',expand=True,padx=22,pady=(0,8))
    state={'n':conf['computadoras'],'filas':[], 'serie':[], 'clock':0.0,'job':None,'running':False,'last':0.0,'chart_at':-1.0}
    velocidad=tk.StringVar(value='1 min/s')
    ritmos={'Tiempo real':1/60,'1 min/s':1,'5 min/s':5,'15 min/s':15}
    speedbox=tk.Frame(form,bg=bg); speedbox.pack(side='right',padx=4)
    label(speedbox,'Velocidad del reloj',10,muted,bg=bg).pack(anchor='w')
    ttk.Combobox(speedbox,textvariable=velocidad,values=list(ritmos),state='readonly',width=12).pack(pady=3)
    def detener():
        if state['job'] is not None:
            root.after_cancel(state['job']); state['job']=None
        state['running']=False; play.config(text='▶ Iniciar animación')
    def actual():
        return estado_en(state['n'],state['filas'],state['clock']) if state['serie'] else {'minuto':0,'ocupados':0,'en_espera':0,'finalizados':0,'ocupacion_pct':0}
    def dibujar(event=None):
        n=state['n']; a=actual(); busy={f['pc'] for f in state['filas'] if f['inicio_min']<=a['minuto']<f['fin_min']}
        canvas.delete('all'); w=max(canvas.winfo_width(),100); h=max(canvas.winfo_height(),100)
        scale=max(.001,min((w-64)/10800,(h-50)/8800)); ox=(w-10000*scale)/2; oy=(h+8000*scale)/2-4
        def xy(x,y): return ox+x*scale,oy-y*scale
        def rect(x,y,a,b,c,fill=''): canvas.create_rectangle(*xy(x,y),*xy(x+a,y+b),outline=c,fill=fill,width=1.4)
        for x in range(0,10001,500): canvas.create_line(*xy(x,0),*xy(x,8000),fill='#26364a')
        for y in range(0,8001,500): canvas.create_line(*xy(0,y),*xy(10000,y),fill='#26364a')
        canvas.create_line(*xy(0,1600),*xy(0,8000),*xy(10000,8000),*xy(10000,0),*xy(0,0),*xy(0,400),fill=fg,width=2)
        canvas.create_line(*xy(0,400),*xy(1200,400),fill=fg,width=2)
        rect(4100,6900,1800,650,muted); canvas.create_text(*xy(5000,7225),text='DOCENTE',fill=fg,font=('Segoe UI',9))
        for i,(x,y) in enumerate(posiciones(n),1):
            c=amber if i in busy else green
            rect(x,y,1200,650,muted); rect(x+350,y+250,500,250,c,'#6b4c2c' if i in busy else '#164a43'); rect(x+430,y+90,340,90,muted)
            canvas.create_oval(*xy(x+400,y-480),*xy(x+800,y-80),outline=c,fill=c if i in busy else '')
            canvas.create_text(*xy(x+600,y+850),text=f'PC-{i:02}',fill=c,font=('Segoe UI',8,'bold'))
        # Animación esquemática: los mismos registros FIFO controlan los avatares.
        t=a['minuto']; locs=posiciones(n)
        def persona(px,py,num,color):
            X,Y=xy(px,py); rr=max(4,min(9,145*scale))
            canvas.create_oval(X-rr,Y-rr,X+rr,Y+rr,fill=color,outline='#e0f2fe',width=1)
            if rr>=5: canvas.create_text(X,Y,text=str(num),fill='#081522',font=('Segoe UI',6,'bold'))
        def camino(puntos,u):
            u=max(0,min(.99999,u)); v=u*(len(puntos)-1); j=int(v); f=v-j
            (x1,y1),(x2,y2)=puntos[j:j+2]
            return x1+(x2-x1)*f,y1+(y2-y1)*f
        cola=[f for f in state['filas'] if f['inicio_min']>t]
        for j,f in enumerate(cola[:12]):
            persona(500+j*520,320,f['estudiante'],amber)
        if cola:
            canvas.create_text(*xy(7400,320),text=f'COLA: {len(cola)}',fill=amber,font=('Segoe UI',9,'bold'))
        for f in state['filas']:
            x,y=locs[f['pc']-1]; asiento=(x+600,y-280)
            ini,fin=f['inicio_min'],f['fin_min']; trans=min(2.0,(fin-ini)*.22)
            if ini<=t<fin:
                if t-ini<trans:
                    px,py=camino([(120,1000),(600,1000),(600,y-280),asiento],(t-ini)/trans)
                else: px,py=asiento
                persona(px,py,f['estudiante'],accent)
            elif fin<=t<fin+trans and t<state['serie'][-1]['minuto']:
                px,py=camino([asiento,(600,y-280),(600,1000),(120,1000)],(t-fin)/trans)
                persona(px,py,f['estudiante'],green)
        canvas.create_text(*xy(5000,8300),text='10.00 m',fill=green,font=('Segoe UI',9))
        canvas.create_text(*xy(10400,4000),text='8 m',fill=green,font=('Segoe UI',9))
    def velocimetro(event=None):
        gauge.delete('all'); w=max(gauge.winfo_width(),100); h=max(gauge.winfo_height(),100)
        cx=w/2; cy=h-51; r=max(25,min(w*.36,h-78)); box=(cx-r,cy-r,cx+r,cy+r)
        for start,extent,c in [(180,-72,green),(108,-54,amber),(54,-54,red)]:
            gauge.create_arc(*box,start=start,extent=extent,style='arc',outline=c,width=13)
        for value in (0,25,50,75,100):
            ang=math.radians(180-value*1.8); rr=r+15
            gauge.create_text(cx+rr*math.cos(ang),cy-rr*math.sin(ang),text=str(value),fill=muted,font=('Segoe UI',8))
        p=actual()['ocupacion_pct']; a=math.radians(180-p*1.8)
        gauge.create_line(cx,cy,cx+(r-15)*math.cos(a),cy-(r-15)*math.sin(a),fill=fg,width=3)
        gauge.create_oval(cx-5,cy-5,cx+5,cy+5,fill=fg,outline='')
        c=green if p<40 else amber if p<70 else red
        gauge.create_text(cx,cy+17,text=f'{p:g}%',fill=c,font=('Segoe UI',24,'bold'))
        gauge.create_text(cx,cy+40,text='OCUPACIÓN  •  '+('LIBRE' if p==0 else 'NORMAL' if p<70 else 'ALTA'),fill=muted,font=('Segoe UI',9,'bold'))
    def grafico(event=None):
        if not state['serie']: return
        dibujar_serie(ax,state['serie'],actual())
        state['cursor']=ax.lines[-1]
        state['chart_at']=time.monotonic()
        chart.draw_idle()
    def refrescar(full=False):
        a=actual(); dibujar(); velocimetro()
        if full or 'cursor' not in state: grafico()
        elif time.monotonic()-state['chart_at']>=.25:
            state['cursor'].set_xdata([a['minuto'],a['minuto']]); chart.draw_idle()
            state['chart_at']=time.monotonic()
        for l,v in zip(live_labels,[f"{a['minuto']:.1f} min",a['en_espera'],a['finalizados']]): l.config(text=v)
    def avanzar():
        state['job']=None
        if not state['running']:return
        now=time.monotonic(); dt=now-state['last']; state['last']=now
        total=state['serie'][-1]['minuto']
        state['clock']=min(total,state['clock']+dt*ritmos[velocidad.get()]); refrescar()
        if state['clock']>=total:
            detener(); refrescar(full=True); status.config(text='Simulación finalizada. Todos los estudiantes fueron atendidos.'); return
        state['job']=root.after(70,avanzar)
    def iniciar():
        if not state['serie']:return
        if state['running']: detener(); status.config(text='Simulación pausada.'); return
        if state['clock']>=state['serie'][-1]['minuto']: state['clock']=0; refrescar(full=True)
        state['running']=True; state['last']=time.monotonic(); play.config(text='Ⅱ Pausar animación')
        status.config(text='Simulación en ejecución: reloj continuo y movimiento esquemático de estudiantes.')
        state['job']=root.after(70,avanzar)
    def reiniciar(): detener(); state['clock']=0; refrescar(full=True)
    def actualizar():
        try:
            n,e,t=[int(v.get()) for v in variables]; r=generar(n,e,t)
            detener(); filas=simular(n,e,t); state.update(n=n,filas=filas,serie=estados(n,filas),clock=0.0)
            for l,v in zip(metric_labels,[f"{r['espera_promedio_min']:g} min",f"{r['tiempo_total_min']} min",r['inmediatos']]): l.config(text=v)
            refrescar(full=True); status.config(text='DXF + CSV + JSON + gráficos PNG actualizados. Publica los cambios con Git para ejecutar GitHub Actions.')
        except Exception as exc: messagebox.showerror('SMART LAB',str(exc))
    def abrir_seguro(ruta):
        try: abrir(ruta)
        except Exception as exc: messagebox.showerror('SMART LAB',str(exc))
    def estado_git():
        try:
            r=subprocess.run(['git','status','--short','--branch'],cwd=BASE,capture_output=True,text=True,timeout=8)
            if r.returncode: messagebox.showinfo('GitHub','La carpeta aún no es un repositorio Git. Publícala desde VS Code.'); return
            messagebox.showinfo('Estado Git',r.stdout+'\nPublica tus commits en GitHub para ejecutar el workflow CI.')
        except (OSError,subprocess.TimeoutExpired): messagebox.showinfo('GitHub','Git no está disponible. Puedes subir los archivos desde el navegador.')
    ttk.Button(form,text='Generar diseño y simular',style='Primary.TButton',command=actualizar).pack(side='left',padx=3,pady=(13,0))
    play=ttk.Button(controls,text='▶ Iniciar animación',style='Primary.TButton',command=iniciar); play.pack(side='left',padx=(0,7))
    ttk.Button(controls,text='Reiniciar',command=reiniciar).pack(side='left',padx=(0,7))
    ttk.Button(controls,text='Abrir plano DXF',command=lambda:abrir_seguro(OUT/'laboratorio.dxf')).pack(side='left',padx=(0,7))
    ttk.Button(controls,text='Gráficos',command=lambda:abrir_seguro(OUT/'graficos.png')).pack(side='left',padx=(0,7))
    ttk.Button(controls,text='Resultados',command=lambda:abrir_seguro(OUT)).pack(side='left',padx=(0,7))
    ttk.Button(controls,text='Estado Git',command=estado_git).pack(side='left')
    label(controls,'FIFO • llegadas simultáneas',9,muted,bg=bg).pack(side='right')
    canvas.bind('<Configure>',dibujar); gauge.bind('<Configure>',velocimetro)
    root.after(100,actualizar); root.mainloop()


def main():
    p=argparse.ArgumentParser(); p.add_argument('--generar',action='store_true'); p.add_argument('--pruebas',action='store_true'); args=p.parse_args()
    preparar_proyecto()
    if args.pruebas: pruebas()
    elif args.generar:
        c=json.loads(CONFIG.read_text(encoding='utf-8'))
        print(json.dumps(generar(c['computadoras'],c['estudiantes'],c['minutos']),indent=2))
    else: interfaz()

if __name__=='__main__': main()
