import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import sqlite3
import unicodedata
from datetime import datetime
import time
import uuid
import requests

# ==========================================
# CONFIGURACION DEL SISTEMA
# ==========================================

USUARIO_CORRECTO = "admin"
CONTRASENA_CORRECTA = "1234"
CONTRASENA_PRECIO = "12345"

# Configuracion Mercado Pago Point Smart
MP_ACCESS_TOKEN = "TU_ACCESS_TOKEN_AQUI"
MP_TERMINAL_ID = "TU_TERMINAL_ID_AQUI"

COLOR_FONDO = "#F1F5F9"
COLOR_AZUL = "#2563EB"


# ==========================================
# CONEXION CON TERMINAL POINT SMART
# ==========================================

class TerminalPointSmart:
    BASE_URL = "https://api.mercadopago.com"

    def __init__(self, access_token: str, terminal_id: str):
        self.access_token = access_token.strip()
        self.terminal_id = terminal_id.strip()

    def _headers(self, idempotency_key: str | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["X-Idempotency-Key"] = idempotency_key
        return headers

    def crear_orden_cobro(self, monto: float, descripcion: str = "Venta mostrador", expiracion: str = "PT3M") -> dict:
        url = f"{self.BASE_URL}/v1/orders"
        payload = {
            "type": "point",
            "total_amount": f"{monto:.2f}",
            "description": descripcion[:140],
            "expiration_time": expiracion,
            "config": {
                "point": {
                    "terminal_id": self.terminal_id,
                    "print_on_terminal": "seller_and_buyer",
                }
            },
        }
        resp = requests.post(
            url,
            json=payload,
            headers=self._headers(str(uuid.uuid4())),
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()

    def consultar_orden(self, order_id: str) -> dict:
        url = f"{self.BASE_URL}/v1/orders/{order_id}"
        resp = requests.get(url, headers=self._headers(), timeout=15)
        resp.raise_for_status()
        return resp.json()

    def esperar_pago(self, order_id: str, timeout_segundos: int = 120, intervalo: int = 3) -> tuple[bool, str]:
        inicio = time.monotonic()
        while time.monotonic() - inicio < timeout_segundos:
            data = self.consultar_orden(order_id)
            estado = str(data.get("status", "")).lower()

            if estado in ("processed", "approved", "completed"):
                return True, f"Pago aprobado (Orden: {order_id})"
            if estado in ("canceled", "cancelled", "expired", "rejected", "failed"):
                return False, f"La orden finalizó con estado: {estado}"

            time.sleep(intervalo)

        return False, "Tiempo de espera agotado en la terminal"


# ==========================================
# CONEXION A LA BASE DE DATOS
# ==========================================

conexion = sqlite3.connect("inventario.db")
cursor = conexion.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    precio REAL NOT NULL,
    cantidad INTEGER NOT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER,
    nombre_producto TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    precio_unitario REAL NOT NULL,
    total REAL NOT NULL,
    metodo_pago TEXT NOT NULL DEFAULT 'Efectivo',
    fecha TEXT NOT NULL
)
""")

# Asegura que bases de datos anteriores tengan la columna metodo_pago
cursor.execute("PRAGMA table_info(ventas)")
columnas_ventas = [col[1] for col in cursor.fetchall()]
if "metodo_pago" not in columnas_ventas:
    cursor.execute("ALTER TABLE ventas ADD COLUMN metodo_pago TEXT NOT NULL DEFAULT 'Efectivo'")

# Tabla de clientes / empresas a los que se les fia
cursor.execute("""
CREATE TABLE IF NOT EXISTS clientes_fiados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    tipo TEXT DEFAULT 'Persona',
    telefono TEXT DEFAULT '',
    notas TEXT DEFAULT '',
    fecha_registro TEXT NOT NULL
)
""")

# Historial de ventas fiadas por cliente
cursor.execute("""
CREATE TABLE IF NOT EXISTS fiados_movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL,
    producto_id INTEGER,
    nombre_producto TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    precio_unitario REAL NOT NULL,
    total REAL NOT NULL,
    pagado REAL NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'Pendiente',
    fecha TEXT NOT NULL,
    FOREIGN KEY (cliente_id) REFERENCES clientes_fiados(id)
)
""")

conexion.commit()

# ==========================================
# VENTANA PRINCIPAL
# ==========================================

ventana = tk.Tk()
ventana.title("Sistema de Inventario")
ventana.configure(bg=COLOR_FONDO)
ventana.resizable(True, True)


def maximizar_ventana():
    try:
        ventana.state("zoomed")
    except tk.TclError:
        try:
            ventana.attributes("-zoomed", True)
        except tk.TclError:
            ancho = ventana.winfo_screenwidth()
            alto = ventana.winfo_screenheight()
            ventana.geometry(f"{ancho}x{alto}+0+0")


def cerrar_programa():
    try:
        conexion.close()
    finally:
        ventana.destroy()


ventana.protocol("WM_DELETE_WINDOW", cerrar_programa)
ventana.after(100, maximizar_ventana)

# ==========================================
# FUNCION PARA NORMALIZAR TEXTO
# ==========================================


def normalizar(texto):
    texto = texto.lower().strip()
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFD", texto)
        if unicodedata.category(caracter) != "Mn"
    )


# ==========================================
# INICIO DE SESION
# ==========================================


def iniciar_sesion(event=None):
    usuario = entrada_usuario.get().strip()
    contrasena = entrada_contrasena.get()

    if usuario == USUARIO_CORRECTO and contrasena == CONTRASENA_CORRECTA:
        ventana_login.destroy()
        abrir_inventario()
    else:
        messagebox.showerror("Error", "Usuario o contraseña incorrectos")


ventana_login = tk.Frame(ventana, bg="white", padx=40, pady=30)
ventana_login.place(relx=0.5, rely=0.5, anchor="center")

tk.Label(
    ventana_login,
    text="SISTEMA DE INVENTARIO",
    font=("Arial", 22, "bold"),
    bg="white",
    fg=COLOR_AZUL
).pack(pady=15)

tk.Label(
    ventana_login,
    text="Iniciar sesión",
    font=("Arial", 14),
    bg="white"
).pack(pady=10)

tk.Label(ventana_login, text="Nombre de usuario", bg="white").pack(anchor="w")
entrada_usuario = tk.Entry(ventana_login, font=("Arial", 12), width=30)
entrada_usuario.pack(pady=8)
entrada_usuario.focus_set()

tk.Label(ventana_login, text="Contraseña", bg="white").pack(anchor="w")
entrada_contrasena = tk.Entry(ventana_login, font=("Arial", 12), width=30, show="*")
entrada_contrasena.pack(pady=8)
entrada_contrasena.bind("<Return>", iniciar_sesion)

tk.Button(
    ventana_login,
    text="ACCEDER",
    bg=COLOR_AZUL,
    fg="white",
    font=("Arial", 12, "bold"),
    width=25,
    command=iniciar_sesion
).pack(pady=20)

# ==========================================
# SISTEMA DE INVENTARIO
# ==========================================


def abrir_inventario():
    ventana.title("Administracion de Inventario")

    tk.Label(
        ventana,
        text="SISTEMA DE INVENTARIO",
        font=("Arial", 22, "bold"),
        bg=COLOR_FONDO,
        fg=COLOR_AZUL
    ).pack(pady=15)

    # FORMULARIO DE PRODUCTOS
    formulario = tk.Frame(ventana, bg="white", padx=20, pady=15)
    formulario.pack(fill="x", padx=30)

    tk.Label(formulario, text="Nombre del producto", bg="white").grid(row=0, column=0, padx=10)
    tk.Label(formulario, text="Precio", bg="white").grid(row=0, column=1, padx=10)
    tk.Label(formulario, text="Cantidad (al editar: cantidad a agregar)", bg="white").grid(row=0, column=2, padx=10)

    entrada_nombre = tk.Entry(formulario, width=25)
    entrada_nombre.grid(row=1, column=0, padx=10, pady=10)

    entrada_precio = tk.Entry(formulario, width=15)
    entrada_precio.grid(row=1, column=1, padx=10, pady=10)

    entrada_cantidad = tk.Entry(formulario, width=15)
    entrada_cantidad.grid(row=1, column=2, padx=10, pady=10)

    # BARRA DE BUSQUEDA
    marco_busqueda = tk.Frame(ventana, bg=COLOR_FONDO)
    marco_busqueda.pack(pady=10)

    tk.Label(marco_busqueda, text="⌕", font=("Arial", 20), bg=COLOR_FONDO).pack(side="left", padx=5)

    entrada_busqueda = tk.Entry(marco_busqueda, width=45, font=("Arial", 12))
    entrada_busqueda.pack(side="left", ipady=5)

    # TABLA DE PRODUCTOS
    marco_tabla = tk.Frame(ventana)
    marco_tabla.pack(fill="both", expand=True, padx=30, pady=10)

    tabla = ttk.Treeview(
        marco_tabla,
        columns=("ID", "Nombre", "Precio", "Cantidad"),
        show="headings",
        height=12
    )

    tabla.heading("ID", text="ID")
    tabla.heading("Nombre", text="PRODUCTO")
    tabla.heading("Precio", text="PRECIO")
    tabla.heading("Cantidad", text="CANTIDAD")

    tabla.column("ID", width=60, anchor="center")
    tabla.column("Nombre", width=350)
    tabla.column("Precio", width=150, anchor="center")
    tabla.column("Cantidad", width=150, anchor="center")

    scroll = ttk.Scrollbar(marco_tabla, orient="vertical", command=tabla.yview)
    tabla.configure(yscrollcommand=scroll.set)

    tabla.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    def mostrar_productos(filtro=""):
        for elemento in tabla.get_children():
            tabla.delete(elemento)

        cursor.execute("SELECT id, nombre, precio, cantidad FROM productos ORDER BY id")
        productos = cursor.fetchall()
        texto = normalizar(filtro)

        for producto in productos:
            if texto in normalizar(producto[1]):
                tabla.insert(
                    "",
                    "end",
                    values=(producto[0], producto[1], f"${producto[2]:.2f}", producto[3])
                )

    def limpiar_campos():
        entrada_nombre.delete(0, tk.END)
        entrada_precio.delete(0, tk.END)
        entrada_cantidad.delete(0, tk.END)

    def limpiar_busqueda():
        entrada_busqueda.delete(0, tk.END)
        mostrar_productos()

    def agregar_producto():
        nombre = entrada_nombre.get().strip()

        try:
            precio = float(entrada_precio.get())
            cantidad = int(entrada_cantidad.get())
            if not nombre or precio < 0 or cantidad < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Ingresa datos validos para el producto")
            return

        cursor.execute(
            "INSERT INTO productos (nombre, precio, cantidad) VALUES (?, ?, ?)",
            (nombre, precio, cantidad)
        )
        conexion.commit()

        mostrar_productos(entrada_busqueda.get())
        limpiar_campos()
        messagebox.showinfo("Correcto", "Producto agregado correctamente")

    def seleccionar_producto(event):
        seleccionado = tabla.selection()
        if seleccionado:
            datos = tabla.item(seleccionado[0], "values")
            limpiar_campos()
            entrada_nombre.insert(0, datos[1])
            entrada_precio.insert(0, datos[2].replace("$", ""))

    tabla.bind("<<TreeviewSelect>>", seleccionar_producto)

    def editar_producto():
        seleccionado = tabla.selection()
        if not seleccionado:
            messagebox.showwarning("Aviso", "Selecciona un producto de la tabla")
            return

        datos = tabla.item(seleccionado[0], "values")
        producto_id = datos[0]
        nombre = entrada_nombre.get().strip()

        try:
            precio = float(entrada_precio.get())
            texto_cantidad = entrada_cantidad.get().strip()
            cantidad_a_sumar = int(texto_cantidad) if texto_cantidad else 0
            if not nombre or precio < 0 or cantidad_a_sumar < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Verifica el nombre, el precio y la cantidad ingresada")
            return

        cursor.execute("SELECT precio, cantidad FROM productos WHERE id = ?", (producto_id,))
        producto_actual = cursor.fetchone()

        if producto_actual is None:
            messagebox.showerror("Error", "No se encontró el producto seleccionado")
            return

        precio_actual, cantidad_actual = producto_actual

        if round(precio, 2) != round(float(precio_actual), 2):
            contrasena = simpledialog.askstring(
                "Autorización requerida",
                "Para cambiar el precio, ingresa la contraseña:",
                show="*",
                parent=ventana
            )
            if contrasena is None:
                return
            if contrasena != CONTRASENA_PRECIO:
                messagebox.showerror("Acceso denegado", "Contraseña incorrecta. El precio no fue modificado.")
                return

        nueva_cantidad = cantidad_actual + cantidad_a_sumar

        cursor.execute(
            "UPDATE productos SET nombre = ?, precio = ?, cantidad = ? WHERE id = ?",
            (nombre, precio, nueva_cantidad, producto_id)
        )
        conexion.commit()

        mostrar_productos(entrada_busqueda.get())
        limpiar_campos()

        messagebox.showinfo(
            "Correcto",
            f"Producto actualizado correctamente.\n"
            f"Existencia anterior: {cantidad_actual}\n"
            f"Unidades agregadas: {cantidad_a_sumar}\n"
            f"Nueva existencia: {nueva_cantidad}"
        )

    def eliminar_producto():
        seleccionado = tabla.selection()
        if not seleccionado:
            messagebox.showwarning("Aviso", "Selecciona un producto")
            return

        datos = tabla.item(seleccionado[0], "values")
        producto_id = datos[0]

        if messagebox.askyesno("Confirmar", "¿Deseas eliminar este producto?"):
            cursor.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
            conexion.commit()
            mostrar_productos(entrada_busqueda.get())
            limpiar_campos()
            messagebox.showinfo("Correcto", "Producto eliminado")

    # ======================================
    # VENTANA DE VENTAS (CONTADO / POINT SMART)
    # ======================================

    def abrir_ventas():
        cursor.execute("""
            SELECT id, nombre, precio, cantidad
            FROM productos
            WHERE cantidad > 0
            ORDER BY nombre
        """)
        productos_disponibles = cursor.fetchall()

        if not productos_disponibles:
            messagebox.showwarning("Sin productos", "No hay productos disponibles para vender")
            return

        ventana_ventas = tk.Toplevel(ventana)
        ventana_ventas.title("Registrar venta")
        ventana_ventas.geometry("450x540")
        ventana_ventas.configure(bg="white")
        ventana_ventas.resizable(False, False)
        ventana_ventas.transient(ventana)
        ventana_ventas.grab_set()

        tk.Label(
            ventana_ventas,
            text="REGISTRAR VENTA",
            font=("Arial", 19, "bold"),
            bg="white",
            fg=COLOR_AZUL
        ).pack(pady=16)

        tk.Label(
            ventana_ventas,
            text="🔎 Buscar producto para vender:",
            font=("Arial", 11, "bold"),
            bg="white"
        ).pack(pady=4)

        mapa_productos = {
            f"{p[1]} - Disponibles: {p[3]}": p
            for p in productos_disponibles
        }
        opciones = list(mapa_productos.keys())

        combo_producto = ttk.Combobox(
            ventana_ventas,
            values=opciones,
            width=42,
            state="normal"
        )
        combo_producto.pack(pady=6)

        tk.Label(
            ventana_ventas,
            text="¿Cuantos articulos se venderan?",
            font=("Arial", 11, "bold"),
            bg="white"
        ).pack(pady=6)

        entrada_venta = tk.Entry(
            ventana_ventas,
            font=("Arial", 12),
            justify="center",
            width=20
        )
        entrada_venta.pack(pady=4)

        tk.Label(
            ventana_ventas,
            text="Método de pago:",
            font=("Arial", 11, "bold"),
            bg="white"
        ).pack(pady=(8, 3))

        combo_pago = ttk.Combobox(
            ventana_ventas,
            values=["Efectivo", "Point Smart (Tarjeta)"],
            width=28,
            state="readonly"
        )
        combo_pago.set("Efectivo")
        combo_pago.pack(pady=3)

        etiqueta_precio = tk.Label(
            ventana_ventas,
            text="Precio por unidad: $0.00",
            font=("Arial", 11),
            bg="white"
        )
        etiqueta_precio.pack(pady=6)

        etiqueta_disponible = tk.Label(
            ventana_ventas,
            text="Disponibles: 0",
            font=("Arial", 11),
            bg="white"
        )
        etiqueta_disponible.pack(pady=3)

        etiqueta_total = tk.Label(
            ventana_ventas,
            text="TOTAL: $0.00",
            font=("Arial", 17, "bold"),
            fg="#16A34A",
            bg="white"
        )
        etiqueta_total.pack(pady=12)

        def obtener_producto():
            seleccion = combo_producto.get().strip()
            if seleccion in mapa_productos:
                return mapa_productos[seleccion]

            texto_norm = normalizar(seleccion)
            if not texto_norm:
                return None

            coincidencias = [
                p for p in productos_disponibles
                if texto_norm in normalizar(p[1])
            ]
            if len(coincidencias) == 1:
                return coincidencia_unica(coincidencias)
            return None

        def coincidencia_unica(lista):
            return lista[0]

        def actualizar_total(event=None):
            producto = obtener_producto()

            if producto is None:
                etiqueta_precio.config(text="Precio por unidad: $0.00")
                etiqueta_disponible.config(text="Disponibles: 0")
                etiqueta_total.config(text="TOTAL: $0.00")
                return

            _, _, precio, cantidad = producto
            etiqueta_precio.config(text=f"Precio por unidad: ${precio:.2f}")
            etiqueta_disponible.config(text=f"Disponibles: {cantidad}")

            try:
                unidades = int(entrada_venta.get())
                if unidades < 0:
                    raise ValueError
                etiqueta_total.config(text=f"TOTAL: ${unidades * precio:.2f}")
            except ValueError:
                etiqueta_total.config(text="TOTAL: $0.00")

        def filtrar_productos(event=None):
            if event and event.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape", "Tab", "BackSpace"):
                actualizar_total()
                return

            texto = normalizar(combo_producto.get())
            coincidencias = [
                opcion for opcion in opciones
                if texto in normalizar(opcion)
            ] if texto else opciones

            combo_producto["values"] = coincidencias
            actualizar_total()

        combo_producto.bind("<KeyRelease>", filtrar_productos)
        combo_producto.bind("<<ComboboxSelected>>", actualizar_total)
        entrada_venta.bind("<KeyRelease>", actualizar_total)

        def confirmar_venta():
            producto = obtener_producto()
            if producto is None:
                messagebox.showwarning("Aviso", "Selecciona un producto válido de la lista", parent=ventana_ventas)
                return

            producto_id, nombre, precio, cantidad_actual = producto
            metodo_pago = combo_pago.get() or "Efectivo"

            try:
                unidades = int(entrada_venta.get())
                if unidades <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Cantidad incorrecta", "Ingresa una cantidad valida", parent=ventana_ventas)
                return

            if unidades > cantidad_actual:
                messagebox.showerror(
                    "Inventario insuficiente",
                    f"Solo tienes {cantidad_actual} unidades disponibles",
                    parent=ventana_ventas
                )
                return

            total = round(precio * unidades, 2)

            confirmar = messagebox.askyesno(
                "Confirmar venta",
                f"Producto: {nombre}\n"
                f"Cantidad: {unidades}\n"
                f"Precio por unidad: ${precio:.2f}\n"
                f"Método de pago: {metodo_pago}\n"
                f"TOTAL DE LA VENTA: ${total:.2f}\n\n"
                "¿Deseas registrar esta venta?",
                parent=ventana_ventas
            )
            if not confirmar:
                return

            if metodo_pago == "Point Smart (Tarjeta)":
                if (
                    not MP_ACCESS_TOKEN
                    or not MP_TERMINAL_ID
                    or MP_ACCESS_TOKEN == "TU_ACCESS_TOKEN_AQUI"
                    or MP_TERMINAL_ID == "TU_TERMINAL_ID_AQUI"
                ):
                    messagebox.showerror(
                        "Configuración faltante",
                        "Configura MP_ACCESS_TOKEN y MP_TERMINAL_ID al inicio del código.",
                        parent=ventana_ventas
                    )
                    return

                try:
                    terminal = TerminalPointSmart(MP_ACCESS_TOKEN, MP_TERMINAL_ID)
                    orden = terminal.crear_orden_cobro(
                        monto=total,
                        descripcion=f"{unidades}x {nombre}"
                    )
                    order_id = orden.get("id")
                    if not order_id:
                        messagebox.showerror(
                            "Error Point Smart",
                            "No se recibió el ID de la orden de Mercado Pago.",
                            parent=ventana_ventas
                        )
                        return

                    messagebox.showinfo(
                        "Cobro enviado a Point Smart",
                        f"Se envió un cobro por ${total:.2f} a tu Point Smart.\n"
                        "Pide al cliente que realice el pago en la terminal y pulsa Aceptar para verificar.",
                        parent=ventana_ventas
                    )

                    aprobado, detalle = terminal.esperar_pago(order_id, timeout_segundos=90)
                    if not aprobado:
                        messagebox.showwarning("Pago no completado", detalle, parent=ventana_ventas)
                        return

                except requests.RequestException as err:
                    messagebox.showerror(
                        "Error de conexión",
                        f"No se pudo comunicar con Point Smart:\n{err}",
                        parent=ventana_ventas
                    )
                    return

            fecha_hora_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            try:
                cursor.execute("""
                    UPDATE productos
                    SET cantidad = cantidad - ?
                    WHERE id = ? AND cantidad >= ?
                """, (unidades, producto_id, unidades))

                if cursor.rowcount == 0:
                    conexion.rollback()
                    messagebox.showerror("Error", "No hay suficientes unidades disponibles", parent=ventana_ventas)
                    return

                cursor.execute("""
                    INSERT INTO ventas (
                        producto_id,
                        nombre_producto,
                        cantidad,
                        precio_unitario,
                        total,
                        metodo_pago,
                        fecha
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (producto_id, nombre, unidades, precio, total, metodo_pago, fecha_hora_local))

                conexion.commit()
                mostrar_productos(entrada_busqueda.get())
                limpiar_campos()

                messagebox.showinfo(
                    "Venta realizada",
                    f"Venta registrada correctamente.\n\n"
                    f"Articulo: {nombre}\n"
                    f"Unidades vendidas: {unidades}\n"
                    f"Método de pago: {metodo_pago}\n"
                    f"Total cobrado: ${total:.2f}\n"
                    f"Existencias restantes: {cantidad_actual - unidades}",
                    parent=ventana_ventas
                )
                ventana_ventas.destroy()

            except sqlite3.Error as error:
                conexion.rollback()
                messagebox.showerror("Error de base de datos", f"No se pudo registrar la venta:\n{error}", parent=ventana_ventas)

        tk.Button(
            ventana_ventas,
            text="CONFIRMAR VENTA",
            bg="#16A34A",
            fg="white",
            font=("Arial", 12, "bold"),
            width=25,
            command=confirmar_venta
        ).pack(pady=12)

        tk.Button(
            ventana_ventas,
            text="CANCELAR",
            bg="#64748B",
            fg="white",
            width=25,
            command=ventana_ventas.destroy
        ).pack(pady=4)

    # ======================================
    # HISTORIAL DE VENTAS POR DIA
    # ======================================

    def mostrar_historial():
        historial = tk.Toplevel(ventana)
        historial.title("Historial de ventas")
        historial.geometry("1020x550")
        historial.configure(bg=COLOR_FONDO)

        tk.Label(
            historial,
            text="HISTORIAL DE VENTAS",
            font=("Arial", 20, "bold"),
            fg=COLOR_AZUL,
            bg=COLOR_FONDO
        ).pack(pady=15)

        marco_fecha = tk.Frame(historial, bg=COLOR_FONDO)
        marco_fecha.pack(pady=10)

        tk.Label(
            marco_fecha,
            text="Seleccionar dia:",
            font=("Arial", 12, "bold"),
            bg=COLOR_FONDO
        ).pack(side="left", padx=10)

        fecha_actual = datetime.now().strftime("%Y-%m-%d")

        cursor.execute("""
            SELECT DISTINCT substr(fecha, 1, 10)
            FROM ventas
            WHERE fecha IS NOT NULL AND fecha != ''
            ORDER BY substr(fecha, 1, 10) DESC
        """)
        fechas_guardadas = [registro[0] for registro in cursor.fetchall() if registro[0]]

        if fecha_actual not in fechas_guardadas:
            fechas_guardadas.insert(0, fecha_actual)

        combo_fecha = ttk.Combobox(
            marco_fecha,
            values=fechas_guardadas,
            width=18,
            state="readonly"
        )
        combo_fecha.set(fecha_actual)
        combo_fecha.pack(side="left", padx=10)

        columnas = ("ID", "Producto", "Cantidad", "Precio", "Total", "Pago", "Hora")
        tabla_ventas = ttk.Treeview(historial, columns=columnas, show="headings", height=13)

        for columna in columnas:
            tabla_ventas.heading(columna, text=columna.upper())
            tabla_ventas.column(columna, width=120, anchor="center")

        tabla_ventas.column("Producto", width=210)
        tabla_ventas.column("Pago", width=160)
        tabla_ventas.pack(fill="both", expand=True, padx=20, pady=15)

        etiqueta_resumen = tk.Label(
            historial,
            text="",
            font=("Arial", 13, "bold"),
            bg=COLOR_FONDO,
            fg="#16A34A"
        )
        etiqueta_resumen.pack(pady=12)

        def actualizar_historial(event=None):
            fecha_seleccionada = combo_fecha.get()

            for elemento in tabla_ventas.get_children():
                tabla_ventas.delete(elemento)

            cursor.execute("""
                SELECT
                    id,
                    nombre_producto,
                    cantidad,
                    precio_unitario,
                    total,
                    metodo_pago,
                    substr(fecha, 12, 8)
                FROM ventas
                WHERE substr(fecha, 1, 10) = ?
                ORDER BY id DESC
            """, (fecha_seleccionada,))

            for venta in cursor.fetchall():
                tabla_ventas.insert(
                    "",
                    "end",
                    values=(
                        venta[0],
                        venta[1],
                        venta[2],
                        f"${venta[3]:.2f}",
                        f"${venta[4]:.2f}",
                        venta[5],
                        venta[6]
                    )
                )

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COALESCE(SUM(cantidad), 0),
                    COALESCE(SUM(total), 0)
                FROM ventas
                WHERE substr(fecha, 1, 10) = ?
            """, (fecha_seleccionada,))

            numero_ventas, unidades_vendidas, total_vendido = cursor.fetchone()

            if numero_ventas == 0:
                etiqueta_resumen.config(text="No hay ventas registradas para este dia")
            else:
                etiqueta_resumen.config(
                    text=(
                        f"Ventas: {numero_ventas}    |    "
                        f"Unidades vendidas: {unidades_vendidas}    |    "
                        f"TOTAL DEL DIA: ${total_vendido:.2f}"
                    )
                )

        combo_fecha.bind("<<ComboboxSelected>>", actualizar_historial)

        tk.Button(
            marco_fecha,
            text="ACTUALIZAR",
            bg=COLOR_AZUL,
            fg="white",
            command=actualizar_historial
        ).pack(side="left", padx=10)

        actualizar_historial()

    # ======================================
    # APARTADO DE FIADOS POR CLIENTE / EMPRESA
    # ======================================

    def abrir_detalle_cliente(cliente_id, on_actualizar_lista):
        cursor.execute(
            "SELECT id, nombre, tipo, telefono, notas FROM clientes_fiados WHERE id = ?",
            (cliente_id,)
        )
        cliente = cursor.fetchone()
        if not cliente:
            return

        _, nombre_cliente, tipo_cliente, telefono_cliente, notas_cliente = cliente

        win_cliente = tk.Toplevel(ventana)
        win_cliente.title(f"Fiados - {nombre_cliente}")
        win_cliente.geometry("980x580")
        win_cliente.configure(bg=COLOR_FONDO)
        win_cliente.transient(ventana)

        encabezado = tk.Frame(win_cliente, bg="white", padx=20, pady=12)
        encabezado.pack(fill="x", padx=20, pady=(15, 8))

        tk.Label(
            encabezado,
            text=f"{nombre_cliente}  [{tipo_cliente}]",
            font=("Arial", 18, "bold"),
            bg="white",
            fg=COLOR_AZUL
        ).pack(anchor="w")

        info_extra = f"Teléfono: {telefono_cliente or 'No registrado'}"
        if notas_cliente:
            info_extra += f"   |   Nota: {notas_cliente}"

        tk.Label(
            encabezado,
            text=info_extra,
            font=("Arial", 10),
            bg="white",
            fg="#475569"
        ).pack(anchor="w", pady=(4, 0))

        marco_hist = tk.Frame(win_cliente)
        marco_hist.pack(fill="both", expand=True, padx=20, pady=8)

        columnas_fiado = (
            "ID",
            "Producto",
            "Cant.",
            "P. Unit.",
            "Total",
            "Pagado",
            "Debe",
            "Estado",
            "Fecha / Hora"
        )
        tabla_fiados = ttk.Treeview(
            marco_hist,
            columns=columnas_fiado,
            show="headings",
            height=12
        )

        anchos = {
            "ID": 55,
            "Producto": 210,
            "Cant.": 65,
            "P. Unit.": 90,
            "Total": 95,
            "Pagado": 95,
            "Debe": 95,
            "Estado": 95,
            "Fecha / Hora": 150
        }

        for col in columnas_fiado:
            tabla_fiados.heading(col, text=col.upper())
            tabla_fiados.column(col, width=anchos[col], anchor="center")
        tabla_fiados.column("Producto", anchor="w")

        scroll_f = ttk.Scrollbar(marco_hist, orient="vertical", command=tabla_fiados.yview)
        tabla_fiados.configure(yscrollcommand=scroll_f.set)
        tabla_fiados.pack(side="left", fill="both", expand=True)
        scroll_f.pack(side="right", fill="y")

        etiqueta_deuda = tk.Label(
            win_cliente,
            text="",
            font=("Arial", 14, "bold"),
            bg=COLOR_FONDO,
            fg="#DC2626"
        )
        etiqueta_deuda.pack(pady=6)

        def cargar_historial_cliente():
            for item in tabla_fiados.get_children():
                tabla_fiados.delete(item)

            cursor.execute("""
                SELECT id, nombre_producto, cantidad, precio_unitario, total, pagado, estado, fecha
                FROM fiados_movimientos
                WHERE cliente_id = ?
                ORDER BY id DESC
            """, (cliente_id,))

            deuda_total = 0.0
            for mov in cursor.fetchall():
                mov_id, prod, cant, p_unit, tot, pag, est, fec = mov
                debe = max(0.0, float(tot) - float(pag))
                deuda_total += debe
                tabla_fiados.insert(
                    "",
                    "end",
                    values=(
                        mov_id,
                        prod,
                        cant,
                        f"${p_unit:.2f}",
                        f"${tot:.2f}",
                        f"${pag:.2f}",
                        f"${debe:.2f}",
                        est,
                        fec
                    )
                )

            etiqueta_deuda.config(
                text=f"SALDO PENDIENTE DE {nombre_cliente.upper()}: ${deuda_total:.2f}",
                fg="#DC2626" if deuda_total > 0 else "#16A34A"
            )
            on_actualizar_lista()

        def registrar_venta_fiada():
            cursor.execute("""
                SELECT id, nombre, precio, cantidad
                FROM productos
                WHERE cantidad > 0
                ORDER BY nombre
            """)
            disponibles = cursor.fetchall()

            if not disponibles:
                messagebox.showwarning("Sin productos", "No hay productos disponibles para fiar", parent=win_cliente)
                return

            dlg = tk.Toplevel(win_cliente)
            dlg.title(f"Venta fiada - {nombre_cliente}")
            dlg.geometry("440x430")
            dlg.configure(bg="white")
            dlg.resizable(False, False)
            dlg.transient(win_cliente)
            dlg.grab_set()

            tk.Label(
                dlg,
                text="VENTA A CRÉDITO (FIADO)",
                font=("Arial", 16, "bold"),
                bg="white",
                fg=COLOR_AZUL
            ).pack(pady=16)

            tk.Label(
                dlg,
                text=f"Cliente: {nombre_cliente}",
                font=("Arial", 11, "bold"),
                bg="white"
            ).pack()

            tk.Label(
                dlg,
                text="Producto:",
                font=("Arial", 11),
                bg="white"
            ).pack(pady=(12, 4))

            mapa_prod = {f"{p[1]} - Disp: {p[3]}": p for p in disponibles}
            opciones_p = list(mapa_prod.keys())

            combo_p = ttk.Combobox(dlg, values=opciones_p, width=40, state="normal")
            combo_p.pack(pady=4)

            tk.Label(dlg, text="Cantidad:", font=("Arial", 11), bg="white").pack(pady=(10, 4))
            ent_cant = tk.Entry(dlg, font=("Arial", 12), justify="center", width=18)
            ent_cant.pack(pady=4)

            lbl_info = tk.Label(dlg, text="Precio: $0.00  |  Disp: 0", font=("Arial", 10), bg="white")
            lbl_info.pack(pady=8)

            lbl_tot = tk.Label(dlg, text="TOTAL A FIAR: $0.00", font=("Arial", 15, "bold"), fg="#DC2626", bg="white")
            lbl_tot.pack(pady=8)

            def prod_actual():
                sel = combo_p.get().strip()
                if sel in mapa_prod:
                    return mapa_prod[sel]
                norm = normalizar(sel)
                if not norm:
                    return None
                coinc = [p for p in disponibles if norm in normalizar(p[1])]
                return coinc[0] if len(coinc) == 1 else None

            def recalc(event=None):
                p = prod_actual()
                if not p:
                    lbl_info.config(text="Precio: $0.00  |  Disp: 0")
                    lbl_tot.config(text="TOTAL A FIAR: $0.00")
                    return
                _, _, pr, ca = p
                lbl_info.config(text=f"Precio: ${pr:.2f}  |  Disp: {ca}")
                try:
                    u = int(ent_cant.get())
                    if u < 0:
                        raise ValueError
                    lbl_tot.config(text=f"TOTAL A FIAR: ${u * pr:.2f}")
                except ValueError:
                    lbl_tot.config(text="TOTAL A FIAR: $0.00")

            def filt_p(event=None):
                if event and event.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape", "Tab", "BackSpace"):
                    recalc()
                    return
                t = normalizar(combo_p.get())
                combo_p["values"] = [o for o in opciones_p if t in normalizar(o)] if t else opciones_p
                recalc()

            combo_p.bind("<KeyRelease>", filt_p)
            combo_p.bind("<<ComboboxSelected>>", recalc)
            ent_cant.bind("<KeyRelease>", recalc)

            def guardar_fiado():
                p = prod_actual()
                if not p:
                    messagebox.showwarning("Aviso", "Selecciona un producto válido", parent=dlg)
                    return

                prod_id, prod_nom, precio_u, cant_disp = p
                try:
                    unidades = int(ent_cant.get())
                    if unidades <= 0:
                        raise ValueError
                except ValueError:
                    messagebox.showerror("Error", "Ingresa una cantidad válida", parent=dlg)
                    return

                if unidades > cant_disp:
                    messagebox.showerror("Sin stock", f"Solo hay {cant_disp} disponibles", parent=dlg)
                    return

                total_fiado = round(precio_u * unidades, 2)
                fecha_hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                try:
                    cursor.execute("""
                        UPDATE productos
                        SET cantidad = cantidad - ?
                        WHERE id = ? AND cantidad >= ?
                    """, (unidades, prod_id, unidades))

                    if cursor.rowcount == 0:
                        conexion.rollback()
                        messagebox.showerror("Error", "Stock insuficiente", parent=dlg)
                        return

                    cursor.execute("""
                        INSERT INTO fiados_movimientos (
                            cliente_id, producto_id, nombre_producto, cantidad,
                            precio_unitario, total, pagado, estado, fecha
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 0.0, 'Pendiente', ?)
                    """, (cliente_id, prod_id, prod_nom, unidades, precio_u, total_fiado, fecha_hora))

                    conexion.commit()
                    mostrar_productos(entrada_busqueda.get())
                    cargar_historial_cliente()
                    messagebox.showinfo(
                        "Fiado registrado",
                        f"Se agregaron {unidades} x {prod_nom} (${total_fiado:.2f}) a la cuenta de {nombre_cliente}.",
                        parent=dlg
                    )
                    dlg.destroy()
                except sqlite3.Error as err:
                    conexion.rollback()
                    messagebox.showerror("Error BD", str(err), parent=dlg)

            tk.Button(
                dlg,
                text="GUARDAR VENTA FIADA",
                bg="#DC2626",
                fg="white",
                font=("Arial", 11, "bold"),
                width=24,
                command=guardar_fiado
            ).pack(pady=10)

            tk.Button(
                dlg,
                text="CANCELAR",
                bg="#64748B",
                fg="white",
                width=24,
                command=dlg.destroy
            ).pack()

        def abonar_movimiento():
            sel = tabla_fiados.selection()
            if not sel:
                messagebox.showwarning("Aviso", "Selecciona un movimiento de la tabla para abonar", parent=win_cliente)
                return

            valores = tabla_fiados.item(sel[0], "values")
            mov_id = int(valores[0])
            prod_nom = valores[1]
            total_m = float(valores[4].replace("$", ""))
            pagado_m = float(valores[5].replace("$", ""))
            pendiente_m = round(total_m - pagado_m, 2)

            if pendiente_m <= 0:
                messagebox.showinfo("Pagado", "Ese movimiento ya está liquidado.", parent=win_cliente)
                return

            monto = simpledialog.askfloat(
                "Registrar abono",
                f"Movimiento: {prod_nom}\nSaldo pendiente: ${pendiente_m:.2f}\n\n¿Cuánto abona hoy?",
                minvalue=0.01,
                maxvalue=pendiente_m,
                parent=win_cliente
            )
            if monto is None:
                return

            nuevo_pagado = round(pagado_m + monto, 2)
            nuevo_estado = "Pagado" if nuevo_pagado >= total_m else "Abonado"

            cursor.execute("""
                UPDATE fiados_movimientos
                SET pagado = ?, estado = ?
                WHERE id = ?
            """, (nuevo_pagado, nuevo_estado, mov_id))
            conexion.commit()
            cargar_historial_cliente()
            messagebox.showinfo("Abono registrado", f"Abono de ${monto:.2f} aplicado.", parent=win_cliente)

        barra_acc = tk.Frame(win_cliente, bg=COLOR_FONDO)
        barra_acc.pack(pady=(4, 15))

        tk.Button(
            barra_acc,
            text="+ VENTAS (FIAR)",
            bg="#DC2626",
            fg="white",
            font=("Arial", 11, "bold"),
            width=18,
            command=registrar_venta_fiada
        ).grid(row=0, column=0, padx=8)

        tk.Button(
            barra_acc,
            text="ABONAR / PAGAR",
            bg="#16A34A",
            fg="white",
            font=("Arial", 11, "bold"),
            width=18,
            command=abonar_movimiento
        ).grid(row=0, column=1, padx=8)

        tk.Button(
            barra_acc,
            text="ACTUALIZAR",
            bg=COLOR_AZUL,
            fg="white",
            font=("Arial", 11),
            width=14,
            command=cargar_historial_cliente
        ).grid(row=0, column=2, padx=8)

        cargar_historial_cliente()

    def abrir_fiados():
        win_fiados = tk.Toplevel(ventana)
        win_fiados.title("Clientes y Empresas - Fiados")
        win_fiados.geometry("920x550")
        win_fiados.configure(bg=COLOR_FONDO)
        win_fiados.transient(ventana)

        tk.Label(
            win_fiados,
            text="CUENTAS POR COBRAR (FIADOS)",
            font=("Arial", 20, "bold"),
            bg=COLOR_FONDO,
            fg=COLOR_AZUL
        ).pack(pady=(15, 5))

        tk.Label(
            win_fiados,
            text="Haz doble clic en una persona o empresa para abrir su historial y registrar ventas fiadas",
            font=("Arial", 10),
            bg=COLOR_FONDO,
            fg="#475569"
        ).pack(pady=(0, 10))

        barra_sup = tk.Frame(win_fiados, bg=COLOR_FONDO)
        barra_sup.pack(fill="x", padx=25, pady=5)

        def agregar_cliente():
            dlg_c = tk.Toplevel(win_fiados)
            dlg_c.title("Agregar persona o empresa")
            dlg_c.geometry("400x320")
            dlg_c.configure(bg="white")
            dlg_c.resizable(False, False)
            dlg_c.transient(win_fiados)
            dlg_c.grab_set()

            tk.Label(
                dlg_c,
                text="NUEVO CLIENTE / EMPRESA",
                font=("Arial", 14, "bold"),
                bg="white",
                fg=COLOR_AZUL
            ).pack(pady=15)

            tk.Label(dlg_c, text="Nombre de persona o empresa:", bg="white").pack(anchor="w", padx=35)
            ent_nom = tk.Entry(dlg_c, width=36, font=("Arial", 11))
            ent_nom.pack(pady=(2, 10))
            ent_nom.focus_set()

            tk.Label(dlg_c, text="Tipo:", bg="white").pack(anchor="w", padx=35)
            combo_tipo = ttk.Combobox(dlg_c, values=["Persona", "Empresa"], width=33, state="readonly")
            combo_tipo.set("Persona")
            combo_tipo.pack(pady=(2, 10))

            tk.Label(dlg_c, text="Teléfono (opcional):", bg="white").pack(anchor="w", padx=35)
            ent_tel = tk.Entry(dlg_c, width=36, font=("Arial", 11))
            ent_tel.pack(pady=(2, 10))

            tk.Label(dlg_c, text="Nota (opcional):", bg="white").pack(anchor="w", padx=35)
            ent_nota = tk.Entry(dlg_c, width=36, font=("Arial", 11))
            ent_nota.pack(pady=(2, 12))

            def guardar_cliente():
                nom = ent_nom.get().strip()
                if not nom:
                    messagebox.showwarning("Aviso", "Escribe el nombre de la persona o empresa", parent=dlg_c)
                    return

                fecha_reg = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute("""
                    INSERT INTO clientes_fiados (nombre, tipo, telefono, notas, fecha_registro)
                    VALUES (?, ?, ?, ?, ?)
                """, (nom, combo_tipo.get(), ent_tel.get().strip(), ent_nota.get().strip(), fecha_reg))
                conexion.commit()
                cargar_clientes(ent_buscar_c.get())
                dlg_c.destroy()

            tk.Button(
                dlg_c,
                text="GUARDAR",
                bg="#16A34A",
                fg="white",
                font=("Arial", 11, "bold"),
                width=20,
                command=guardar_cliente
            ).pack()

        tk.Button(
            barra_sup,
            text="+ AGREGAR PERSONA / EMPRESA",
            bg="#16A34A",
            fg="white",
            font=("Arial", 10, "bold"),
            command=agregar_cliente
        ).pack(side="left")

        ent_buscar_c = tk.Entry(barra_sup, width=32, font=("Arial", 11))
        ent_buscar_c.pack(side="right", padx=(5, 0), ipady=3)
        tk.Label(barra_sup, text="Buscar:", bg=COLOR_FONDO, font=("Arial", 10, "bold")).pack(side="right")

        marco_c = tk.Frame(win_fiados)
        marco_c.pack(fill="both", expand=True, padx=25, pady=12)

        cols_c = ("ID", "Nombre", "Tipo", "Teléfono", "Total Fiado", "Pagado", "Saldo Pendiente")
        tabla_clientes = ttk.Treeview(marco_c, columns=cols_c, show="headings", height=13)

        anchos_c = {
            "ID": 55,
            "Nombre": 250,
            "Tipo": 95,
            "Teléfono": 120,
            "Total Fiado": 115,
            "Pagado": 110,
            "Saldo Pendiente": 130
        }

        for c in cols_c:
            tabla_clientes.heading(c, text=c.upper())
            tabla_clientes.column(c, width=anchos_c[c], anchor="center")
        tabla_clientes.column("Nombre", anchor="w")

        scroll_c = ttk.Scrollbar(marco_c, orient="vertical", command=tabla_clientes.yview)
        tabla_clientes.configure(yscrollcommand=scroll_c.set)
        tabla_clientes.pack(side="left", fill="both", expand=True)
        scroll_c.pack(side="right", fill="y")

        etiqueta_total_fiados = tk.Label(
            win_fiados,
            text="",
            font=("Arial", 13, "bold"),
            bg=COLOR_FONDO,
            fg="#DC2626"
        )
        etiqueta_total_fiados.pack(pady=(0, 12))

        def cargar_clientes(filtro=""):
            for item in tabla_clientes.get_children():
                tabla_clientes.delete(item)

            cursor.execute("""
                SELECT
                    c.id,
                    c.nombre,
                    c.tipo,
                    c.telefono,
                    COALESCE(SUM(m.total), 0) AS total_f,
                    COALESCE(SUM(m.pagado), 0) AS total_p
                FROM clientes_fiados c
                LEFT JOIN fiados_movimientos m ON m.cliente_id = c.id
                GROUP BY c.id
                ORDER BY c.nombre
            """)

            texto_f = normalizar(filtro)
            deuda_global = 0.0

            for fila in cursor.fetchall():
                cid, cnom, ctip, ctel, tf, tp = fila
                if texto_f and texto_f not in normalizar(cnom):
                    continue
                saldo = max(0.0, float(tf) - float(tp))
                deuda_global += saldo
                tabla_clientes.insert(
                    "",
                    "end",
                    values=(cid, cnom, ctip, ctel or "-", f"${tf:.2f}", f"${tp:.2f}", f"${saldo:.2f}")
                )

            etiqueta_total_fiados.config(text=f"CARTERA TOTAL PENDIENTE POR COBRAR: ${deuda_global:.2f}")

        def al_doble_clic(event):
            sel = tabla_clientes.selection()
            if not sel:
                return
            cid = int(tabla_clientes.item(sel[0], "values")[0])
            abrir_detalle_cliente(cid, lambda: cargar_clientes(ent_buscar_c.get()))

        tabla_clientes.bind("<Double-1>", al_doble_clic)
        ent_buscar_c.bind("<KeyRelease>", lambda e: cargar_clientes(ent_buscar_c.get()))

        cargar_clientes()

    # ======================================
    # BUSQUEDA EN TIEMPO REAL Y BOTONES
    # ======================================

    def actualizar_busqueda(event=None):
        mostrar_productos(entrada_busqueda.get())

    entrada_busqueda.bind("<KeyRelease>", actualizar_busqueda)

    botones = tk.Frame(ventana, bg=COLOR_FONDO)
    botones.pack(pady=12)

    tk.Button(botones, text="AGREGAR", bg="#16A34A", fg="white", width=13, command=agregar_producto).grid(row=0, column=0, padx=5)
    tk.Button(botones, text="EDITAR", bg=COLOR_AZUL, fg="white", width=13, command=editar_producto).grid(row=0, column=1, padx=5)
    tk.Button(botones, text="ELIMINAR", bg="#DC2626", fg="white", width=13, command=eliminar_producto).grid(row=0, column=2, padx=5)
    tk.Button(botones, text="LIMPIAR", bg="#64748B", fg="white", width=13, command=limpiar_campos).grid(row=0, column=3, padx=5)
    tk.Button(botones, text="VENTAS", bg="#059669", fg="white", width=13, font=("Arial", 10, "bold"), command=abrir_ventas).grid(row=0, column=4, padx=5)
    tk.Button(botones, text="HISTORIAL", bg="#7C3AED", fg="white", width=13, command=mostrar_historial).grid(row=0, column=5, padx=5)
    tk.Button(botones, text="FIADOS", bg="#D97706", fg="white", width=13, font=("Arial", 10, "bold"), command=abrir_fiados).grid(row=0, column=6, padx=5)

    tk.Button(marco_busqueda, text="✕", command=limpiar_busqueda).pack(side="left", padx=5)

    mostrar_productos()


ventana.mainloop()
