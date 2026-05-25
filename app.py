from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import pandas as pd
from datetime import datetime, timedelta

app = Flask(__name__)
# Una clave secreta para poder mostrar los mensajes de alerta (flash) en las pantallas
app.secret_key = 'tu_clave_secreta_universitaria'

HORAS_MAESTRAS = [
    "07:30-08:15", "08:15-09:00", "09:15-10:00", "10:00-10:45",
    "11:00-11:45", "11:45-12:30", "12:45-13:30", "13:30-14:15",
    "14:15-15:00", "15:15-16:00", "16:00-16:45", "17:00-17:45",
    "17:45-18:30", "19:00-19:45", "19:45-20:30", "20:45-21:30",
    "21:30-22:15"
]

TRADUCCION_DIAS = {
    0: 'Lunes', 1: 'Martes', 2: 'Miercoles',
    3: 'Jueves', 4: 'Viernes', 5: 'Sabado', 6: 'Domingo'
}

DB_PATH = 'horarios_aulas.db'

# Ruta Principal: Redirecciona automáticamente al buscador
@app.route('/')
def index():
    return redirect(url_for('buscar'))

# Ruta del Buscador Inteligente
@app.route('/buscar', methods=['GET', 'POST'])
def buscar():
    resultados = None
    busqueda_realizada = False
    datos_formulario = {}

    if request.method == 'POST':
        fecha = request.form.get('fecha')
        hora_inicio = request.form.get('hora_inicio')
        hora_fin = request.form.get('hora_fin')
        capacidad = int(request.form.get('capacidad', 0))
        tipo = request.form.get('tipo')

        datos_formulario = {
            'fecha': fecha, 'hora_inicio': hora_inicio, 
            'hora_fin': hora_fin, 'capacidad': capacidad, 'tipo': tipo
        }
        busqueda_realizada = True

        # Tu lógica de Colab: Convertir fecha a día de la semana
        fecha_obj = datetime.strptime(fecha, "%Y-%m-%d")
        dia_semana_excel = TRADUCCION_DIAS[fecha_obj.weekday()]

        # Regla de oro para detectar bloques institucionales afectados
        bloques_en_rango = []
        for bloque in HORAS_MAESTRAS:
            inicio_bloque, fin_bloque = bloque.split('-')
            if inicio_bloque < hora_fin and fin_bloque > hora_inicio:
                bloques_en_rango.append(bloque)

        cantidad_bloques = len(bloques_en_rango)
        
        if cantidad_bloques > 0:
            conexion = sqlite3.connect(DB_PATH)
            placeholder_bloques = ",".join(["?"] * cantidad_bloques)

            # Súper consulta que cruza Excel (disponibilidad) y Reservas temporales
            query = f"""
                SELECT d.aula, d.capacidad, d.tipo
                FROM disponibilidad d
                WHERE d.dia = ? 
                  AND d.tipo = ? 
                  AND d.capacidad >= ? 
                  AND d.estado = 'Libre'
                  AND d.horario IN ({placeholder_bloques})
                  AND NOT EXISTS (
                      SELECT 1 
                      FROM reservas_temporales r 
                      WHERE r.aula = d.aula 
                        AND r.fecha = ? 
                        AND r.horario = d.horario
                  )
                GROUP d.aula, d.capacidad, d.tipo
                HAVING COUNT(d.horario) = ?
            """
            parametros = [dia_semana_excel, tipo, capacidad] + bloques_en_rango + [fecha, cantidad_bloques]
            
            try:
                df_res = pd.read_sql_query(query, conexion, params=parametros)
                resultados = df_res.to_dict(orient='records')
            except Exception as e:
                flash(f"Error en la base de datos: {e}", "danger")
                resultados = []
            finally:
                conexion.close()
        else:
            resultados = []

    return render_template('buscar.html', resultados=resultados, busqueda_realizada=busqueda_realizada, datos=datos_formulario)

# Ruta para Procesar Reservas
@app.route('/reservar', methods=['GET', 'POST'])
def reservar():
    if request.method == 'POST':
        aula = request.form.get('aula')
        fecha_inicio = request.form.get('fecha')
        hora_inicio = request.form.get('hora_inicio')
        hora_fin = request.form.get('hora_fin')
        actividad = request.form.get('actividad')
        solicitante = request.form.get('solicitante')
        semanas = int(request.form.get('semanas', 1))

        bloques_a_reservar = []
        for bloque in HORAS_MAESTRAS:
            inicio_bloque, fin_bloque = bloque.split('-')
            if inicio_bloque < hora_fin and fin_bloque > hora_inicio:
                bloques_a_reservar.append(bloque)

        if not bloques_a_reservar:
            flash("❌ Rango de horario no válido para los bloques de la institución.", "danger")
            return redirect(url_for('reservar'))

        conexion = sqlite3.connect(DB_PATH)
        cursor = conexion.cursor()
        
        fecha_actual = datetime.strptime(fecha_inicio, "%Y-%m-%d")
        registros = []

        # Lógica de repetición semanal / semestral
        for _ in range(semanas):
            fecha_texto = fecha_actual.strftime("%Y-%m-%d")
            for bloque in bloques_a_reservar:
                registros.append((aula, fecha_texto, bloque, actividad, solicitante))
            fecha_actual += timedelta(days=7)

        try:
            cursor.executemany("""
                INSERT INTO reservas_temporales (aula, fecha, horario, actividad, solicitante)
                VALUES (?, ?, ?, ?, ?)
            """, registros)
            conexion.commit()
            flash(f"🎉 ¡Aula {aula} reservada exitosamente por el periodo seleccionado!", "success")
        except Exception as e:
            flash(f"❌ Error al guardar la reserva: {e}", "danger")
        finally:
            conexion.close()

        return redirect(url_for('buscar'))

    # Si entran por GET, capturamos parámetros de la url por conveniencia si existen
    aula_pre = request.args.get('aula', '')
    fecha_pre = request.args.get('fecha', '')
    ini_pre = request.args.get('hora_inicio', '')
    fin_pre = request.args.get('hora_fin', '')

    return render_template('reservar.html', aula=aula_pre, fecha=fecha_pre, hora_inicio=ini_pre, hora_fin=fin_pre)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
