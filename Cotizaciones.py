import streamlit as st
import fitz  # PyMuPDF
import io
import re

st.set_page_config(page_title="Generador de Cotizaciones - El Bajo", layout="wide")

COLOR_TEXT_BLACK = (18 / 255, 18 / 255, 16 / 255)
COLOR_TEXT_GRAY = (115 / 255, 110 / 255, 100 / 255)
COLOR_HEADER_META = (184 / 255, 179 / 255, 168 / 255)
COLOR_GOLD = (221 / 255, 160 / 255, 50 / 255)
COLOR_LINE_GRAY = (214 / 255, 209 / 255, 196 / 255)
COLOR_WHITE = (1.0, 1.0, 1.0)


def formato_clp(valor: int) -> str:
    return f"${valor:,.0f}".replace(",", ".")


def extraer_numero_invitados(texto: str) -> int:
    coincidencias = re.findall(r"\d+", texto)
    if coincidencias:
        return int(coincidencias[0])
    return 1


def muestrear_color_pdf(page, x: float, y: float) -> tuple:
    pix = page.get_pixmap(clip=fitz.Rect(x, y, x + 2, y + 2))
    r, g, b = pix.pixel(0, 0)[:3]
    return (r / 255.0, g / 255.0, b / 255.0)


def envolver_texto(texto: str, font_obj, font_size: float, ancho_max: float) -> list:
    ancho_seguro = max(20.0, ancho_max * 0.90)
    lineas_resultado = []

    for parrafo in texto.split("\n"):
        if not parrafo.strip():
            continue
        palabras = parrafo.split(" ")
        linea_actual = ""

        for p in palabras:
            if not p:
                continue
            prueba = f"{linea_actual} {p}".strip()
            if font_obj.text_length(prueba, fontsize=font_size) <= ancho_seguro:
                linea_actual = prueba
            else:
                if linea_actual:
                    lineas_resultado.append(linea_actual)
                    linea_actual = ""

                if font_obj.text_length(p, fontsize=font_size) > ancho_seguro:
                    trozo = ""
                    for ch in p:
                        if font_obj.text_length(trozo + ch, fontsize=font_size) <= ancho_seguro:
                            trozo += ch
                        else:
                            if trozo:
                                lineas_resultado.append(trozo)
                            trozo = ch
                    linea_actual = trozo
                else:
                    linea_actual = p

        if linea_actual:
            lineas_resultado.append(linea_actual)

    return lineas_resultado


def dibujar_pildoras(page, x_inicio, y_inicio, ancho_max, items, font_obj, font_name, font_size, bg_cream):
    x_actual = x_inicio
    y_actual = y_inicio
    pad_x = 9
    pad_y = 4.5
    alto_pildora = font_size + (pad_y * 2)
    espacio_x = 6
    espacio_y = 6
    ancho_seguro = max(40.0, ancho_max * 0.94)

    for item in items:
        texto = item.strip()
        if not texto:
            continue

        while font_obj.text_length(texto, fontsize=font_size) + (pad_x * 2) > ancho_seguro and len(texto) > 3:
            texto = texto[:-1]

        ancho_texto = font_obj.text_length(texto, fontsize=font_size)
        ancho_pildora = ancho_texto + (pad_x * 2)

        if x_actual + ancho_pildora > x_inicio + ancho_seguro and x_actual > x_inicio:
            x_actual = x_inicio
            y_actual += alto_pildora + espacio_y

        rect_pildora = fitz.Rect(x_actual, y_actual, x_actual + ancho_pildora, y_actual + alto_pildora)
        page.draw_rect(rect_pildora, color=COLOR_TEXT_BLACK, fill=bg_cream, width=1.0, radius=0.48)
        page.insert_text(
            fitz.Point(x_actual + pad_x, y_actual + pad_y + font_size * 0.82),
            texto,
            fontname=font_name,
            fontsize=font_size,
            color=COLOR_TEXT_BLACK,
        )
        x_actual += ancho_pildora + espacio_x

    return y_actual + alto_pildora


def insertar_texto_derecha(page, x_derecha, y_base, texto, font_obj, font_name, font_size, color):
    ancho = font_obj.text_length(texto, fontsize=font_size)
    page.insert_text(fitz.Point(x_derecha - ancho, y_base), texto, fontname=font_name, fontsize=font_size, color=color)


# --- ESTADO INICIAL ---
if "comidas" not in st.session_state:
    st.session_state.comidas = [
        {
            "modo": "Cápsulas (variedades)",
            "categoria": "",
            "titulo": "Rodizio de pizzas · 15 pizzas",
            "pildoras": "Zócalo, Palta, Porteña, Del Bosque, Vegetariana",
            "descripcion": "",
        }
    ]

if "bebestibles" not in st.session_state:
    st.session_state.bebestibles = [
        {"cant": "60", "titulo": "Botellines de cerveza", "desc": "Royal Guard y Heineken"},
        {"cant": "25", "titulo": "Bebestibles sin alcohol", "desc": "Jugo del día, bebidas y agua mineral\ncon o sin gas"}
    ]

if "valores_items" not in st.session_state:
    st.session_state.valores_items = [
        {"concepto": "Servicio de alimentos y bebestibles", "nota": "(IVA incluido)", "monto": 500000, "por_persona": False},
        {"concepto": "Técnica · sonidista", "nota": "", "monto": 70000, "por_persona": False}
    ]


# --- INTERFAZ STREAMLIT ---
st.title("Generador de Cotizaciones · El Bajo")

with st.sidebar:
    st.header("1. Plantilla Base y Fuentes")
    pdf_base = st.file_uploader("Sube el PDF original de referencia", type=["pdf"])

    st.markdown("---")
    st.subheader("Modo de Cierre de Cotización")
    modo_cierre = st.radio(
        "Formato del bloque final de cobro:",
        options=["Total Evento (Tradicional)", "Valor por Persona + Propina Total"],
        index=0
    )

    st.markdown("---")
    st.subheader("Tipografías (.ttf / .otf)")
    font_regular_file = st.file_uploader("Fuente Cuerpo Regular", type=["ttf", "otf"])
    font_bold_file = st.file_uploader("Fuente Cuerpo Negrita (Bold)", type=["ttf", "otf"])
    font_display_file = st.file_uploader("Fuente Números/Títulos (Display Black)", type=["ttf", "otf"])


col_form, col_preview = st.columns([1.15, 1])

with col_form:
    st.subheader("Datos de Cabecera y Evento")
    subtitulo_cabecera = st.text_input(
        "Tipo de propuesta (debajo del logo EL BAJO)",
        value="PROPUESTA DE EVENTO PRIVADO",
        placeholder="Ej: PROPUESTA DE CUMPLEAÑOS / EVENTO CORPORATIVO"
    )

    c1, c2 = st.columns(2)
    with c1:
        num_cotizacion = st.text_input("N.º Cotización", value="[001]")
        fecha_evento = st.text_input("FECHA", value="Jue 29 oct 2026")
        invitados = st.text_input("INVITADOS", value="40 aprox.")
    with c2:
        fecha_emision = st.text_input("Fecha de Emisión", value="21/10/2026")
        horario = st.text_input("HORARIO", value="PM · [hora]")
        espacio = st.text_area("ESPACIO (usa Enter para 2 líneas)", value="Terraza exclusiva\nT4", height=68)

    st.markdown("---")
    col_c_head, col_c_btn = st.columns([3, 1])
    with col_c_head:
        st.subheader("01 COMIDA")
    with col_c_btn:
        if st.button("+ Agregar Comida", use_container_width=True):
            st.session_state.comidas.append(
                {
                    "modo": "Descriptivo (plato + ingredientes)",
                    "categoria": "",
                    "titulo": "",
                    "pildoras": "",
                    "descripcion": "",
                }
            )
            st.rerun()

    formato_comida = st.text_input("Subtítulo Formato", value="FORMATO CÓCTEL")

    for idx, item_c in enumerate(st.session_state.comidas):
            # Compatibilidad con ítems antiguos en sesión
            item_c.setdefault("modo", "Cápsulas (variedades)")
            item_c.setdefault("categoria", "")
            item_c.setdefault("descripcion", "")

            with st.container(border=True):
                cc_top1, cc_top2 = st.columns([4.2, 1])
                with cc_top1:
                    st.session_state.comidas[idx]["modo"] = st.radio(
                        f"Formato ítem #{idx + 1}",
                        options=["Cápsulas (variedades)", "Descriptivo (plato + ingredientes)"],
                        index=0 if item_c["modo"] == "Cápsulas (variedades)" else 1,
                        horizontal=True,
                        key=f"com_modo_{idx}",
                    )
                with cc_top2:
                    if len(st.session_state.comidas) > 1:
                        st.write("")
                        if st.button("Quitar", key=f"del_com_{idx}", use_container_width=True):
                            st.session_state.comidas.pop(idx)
                            st.rerun()

                if st.session_state.comidas[idx]["modo"] == "Cápsulas (variedades)":
                    st.session_state.comidas[idx]["titulo"] = st.text_input(
                        f"Plato #{idx + 1}",
                        value=item_c["titulo"],
                        key=f"com_tit_{idx}",
                    )
                    st.session_state.comidas[idx]["pildoras"] = st.text_input(
                        f"Variedades #{idx + 1} (separadas por coma)",
                        value=item_c["pildoras"],
                        key=f"com_pil_{idx}",
                    )
                else:
                    dc1, dc2 = st.columns([1.4, 2.6])
                    with dc1:
                        st.session_state.comidas[idx]["categoria"] = st.text_input(
                            "Categoría (opcional)",
                            value=item_c["categoria"],
                            placeholder="Ej: ENTRADA, FONDO",
                            key=f"com_cat_{idx}",
                        )
                    with dc2:
                        st.session_state.comidas[idx]["titulo"] = st.text_input(
                            f"Nombre del plato #{idx + 1}",
                            value=item_c["titulo"],
                            placeholder="Ej: Ceviche Clásico",
                            key=f"com_tit_desc_{idx}",
                        )
                    st.session_state.comidas[idx]["descripcion"] = st.text_area(
                        "Descripción / Ingredientes (admite varias líneas)",
                        value=item_c["descripcion"],
                        placeholder="Ej: Pesca del día, leche de tigre clásica, cebolla morada, cilantro, choclo y camote glaseado.",
                        height=85,
                        key=f"com_desc_{idx}",
                    )

    st.markdown("---")
    col_b_head, col_b_btn = st.columns([3, 1])
    with col_b_head:
        st.subheader("02 BEBESTIBLES")
    with col_b_btn:
        if st.button("+ Agregar Bebestible", use_container_width=True):
            st.session_state.bebestibles.append({"cant": "10", "titulo": "", "desc": ""})
            st.rerun()

    for idx, item_b in enumerate(st.session_state.bebestibles):
        with st.container(border=True):
            bc1, bc2, bc3, bc4 = st.columns([1.2, 2.5, 3, 1])
            with bc1:
                st.session_state.bebestibles[idx]["cant"] = st.text_input("Cant", value=item_b["cant"], key=f"beb_cant_{idx}")
            with bc2:
                st.session_state.bebestibles[idx]["titulo"] = st.text_input("Ítem", value=item_b["titulo"], key=f"beb_tit_{idx}")
            with bc3:
                st.session_state.bebestibles[idx]["desc"] = st.text_area("Detalle", value=item_b["desc"], key=f"beb_desc_{idx}", height=68)
            with bc4:
                st.write("")
                st.write("")
                if len(st.session_state.bebestibles) > 1:
                    if st.button("Quitar", key=f"del_beb_{idx}", use_container_width=True):
                        st.session_state.bebestibles.pop(idx)
                        st.rerun()

    st.markdown("---")
    col_v_head, col_v_btn = st.columns([3, 1])
    with col_v_head:
        st.subheader("03 VALORES")
    with col_v_btn:
        if st.button("+ Agregar Cobro", use_container_width=True):
            st.session_state.valores_items.append({"concepto": "", "nota": "", "monto": 0, "por_persona": False})
            st.rerun()

    for idx, item_v in enumerate(st.session_state.valores_items):
        if "por_persona" not in item_v:
            item_v["por_persona"] = False

        with st.container(border=True):
            vc_top1, vc_top2 = st.columns([3, 2])
            with vc_top1:
                st.session_state.valores_items[idx]["concepto"] = st.text_input(
                    f"Concepto #{idx + 1}",
                    value=item_v["concepto"],
                    key=f"val_con_{idx}"
                )
            with vc_top2:
                st.session_state.valores_items[idx]["nota"] = st.text_input(
                    "Nota gris (opcional)",
                    value=item_v["nota"],
                    key=f"val_not_{idx}"
                )

            vc_bot1, vc_bot2, vc_bot3 = st.columns([2.2, 2.5, 0.8])
            with vc_bot1:
                st.session_state.valores_items[idx]["monto"] = st.number_input(
                    "Monto Total ($)",
                    value=int(item_v["monto"]),
                    step=10000,
                    key=f"val_mon_{idx}"
                )
            with vc_bot2:
                st.write("")
                st.write("")
                st.session_state.valores_items[idx]["por_persona"] = st.checkbox(
                    "Dividir por persona (p/p)",
                    value=bool(item_v["por_persona"]),
                    key=f"val_pp_{idx}",
                    help="Marcado: muestra el valor dividido por los invitados (p/p) en el desglose. Desmarcado: muestra el monto total fijo."
                )
            with vc_bot3:
                st.write("")
                st.write("")
                if len(st.session_state.valores_items) > 1:
                    if st.button("Quitar", key=f"del_val_{idx}", use_container_width=True):
                        st.session_state.valores_items.pop(idx)
                        st.rerun()

    st.markdown("##### Propina y Notas de Cierre")
    vp1, vp2, vp3 = st.columns([2, 2, 2])
    with vp1:
        incluir_propina = st.checkbox("Incluir propina sugerida 10%", value=True)
    with vp2:
        propina_auto = st.checkbox("Calcular 10% automático", value=True, disabled=not incluir_propina)
    with vp3:
        base_propina = st.session_state.valores_items[0]["monto"] if st.session_state.valores_items else 0
        val_propina_def = int(base_propina * 0.10) if propina_auto else 50000
        monto_propina = st.number_input("Monto Propina ($)", value=val_propina_def, step=5000, disabled=(not incluir_propina or propina_auto))

    nc1, nc2 = st.columns(2)
    with nc1:
        nota_total_gris = st.text_input(
            "Nota gris en Total / Valor p/p (opcional)",
            value="",
            placeholder="Ej: (IVA incl.) o + IVA"
        )
    with nc2:
        nota_fijos_gris = st.text_input(
            "Nota gris en Gastos Fijos (opcional)",
            value="",
            placeholder="Ej: + IVA o (IVA incl.)",
            disabled=(modo_cierre == "Total Evento (Tradicional)")
        )

    subtotal_items = sum(i["monto"] for i in st.session_state.valores_items)
    total_evento = subtotal_items + (monto_propina if incluir_propina else 0)

    num_personas = extraer_numero_invitados(invitados)
    if num_personas <= 0:
        num_personas = 1

    items_validos = [v for v in st.session_state.valores_items if v["concepto"].strip() or v["monto"] > 0]
    valor_x_persona = sum(int(round(v["monto"] / num_personas)) for v in items_validos if v.get("por_persona", False))
    costos_fijos_total = sum(int(v["monto"]) for v in items_validos if not v.get("por_persona", False))

    if modo_cierre == "Total Evento (Tradicional)":
        st.markdown(f"**TOTAL EVENTO:** `{formato_clp(total_evento)}` {nota_total_gris} *(base {num_personas} personas)*")
    else:
        resumen_pp = f"**VALOR X PERSONA:** `{formato_clp(valor_x_persona)} p/p` {nota_total_gris}"
        if costos_fijos_total > 0:
            resumen_pp += f" | **COSTOS FIJOS:** `{formato_clp(costos_fijos_total)}` {nota_fijos_gris}"
        if incluir_propina:
            resumen_pp += f" | **PROPINA TOTAL:** `{formato_clp(monto_propina)}`"
        st.markdown(f"{resumen_pp} *(base {num_personas} personas)*")

    st.markdown("---")
    st.subheader("Observaciones / Comentarios (Opcional)")
    observaciones = st.text_area(
        "Texto de observaciones para el cliente",
        value="",
        placeholder="Ej: El horario de término es a las 02:00 hrs. Monto no reembolsable en caso de cancelación con menos de 48 hrs.",
        height=85
    )


# --- PROCESAMIENTO DEL PDF ---
if pdf_base is not None:
    raw_pdf_bytes = pdf_base.getvalue()
    doc = fitz.open(stream=raw_pdf_bytes, filetype="pdf")
    page1 = doc[0]
    W, H = page1.rect.width, page1.rect.height

    COLOR_BG_BLACK = muestrear_color_pdf(page1, W * 0.50, 15)
    COLOR_BG_CREAM = muestrear_color_pdf(page1, W * 0.50, H * 0.90)

    fname_reg = "F_Reg" if font_regular_file else "helv"
    fname_bold = "F_Bold" if font_bold_file else "hebo"
    fname_disp = "F_Disp" if font_display_file else fname_bold

    def registrar_fuentes_en_pagina(p):
        if font_regular_file:
            p.insert_font(fontname=fname_reg, fontbuffer=font_regular_file.getvalue())
        if font_bold_file:
            p.insert_font(fontname=fname_bold, fontbuffer=font_bold_file.getvalue())
        if font_display_file:
            p.insert_font(fontname=fname_disp, fontbuffer=font_display_file.getvalue())

    registrar_fuentes_en_pagina(page1)

    font_obj_reg = fitz.Font(fontbuffer=font_regular_file.getvalue()) if font_regular_file else fitz.Font("helv")
    font_obj_bold = fitz.Font(fontbuffer=font_bold_file.getvalue()) if font_bold_file else fitz.Font("hebo")
    font_obj_disp = fitz.Font(fontbuffer=font_display_file.getvalue()) if font_display_file else font_obj_bold

    # 1. Cabecera en Página 1
    r_propuesta = page1.search_for("PROPUESTA DE EVENTO PRIVADO")
    r_emitida = page1.search_for("Emitida")

    if r_propuesta:
        x_sub = r_propuesta[0].x0
        y_sub_base = r_propuesta[0].y1 - 1.5
        rect_sub = fitz.Rect(x_sub - 2, r_propuesta[0].y0 - 1.5, W * 0.58, r_propuesta[0].y1 + 2.5)
        page1.draw_rect(rect_sub, color=COLOR_BG_BLACK, fill=COLOR_BG_BLACK)
        if subtitulo_cabecera.strip():
            texto_sub_espaciado = " ".join(list(subtitulo_cabecera.strip().upper()))
            page1.insert_text(
                fitz.Point(x_sub, y_sub_base),
                texto_sub_espaciado,
                fontname=fname_reg,
                fontsize=7.8,
                color=COLOR_HEADER_META
            )

    if r_emitida:
        y_meta = r_emitida[0].y1 - 1.5
        page1.draw_rect(fitz.Rect(W * 0.58, r_emitida[0].y0 - 3, W * 0.95, r_emitida[0].y1 + 3), color=COLOR_BG_BLACK, fill=COLOR_BG_BLACK)
        insertar_texto_derecha(page1, W * 0.931, y_meta, f"N.º {num_cotizacion} · Emitida {fecha_emision}", font_obj_reg, fname_reg, 9.5, COLOR_HEADER_META)

    # 2. Grilla 4 columnas en Página 1
    r_fecha_lbl = page1.search_for("FECHA")
    r_horario_lbl = page1.search_for("HORARIO")
    r_inv_lbl = page1.search_for("INVITADOS")
    r_esp_lbl = page1.search_for("ESPACIO")

    if r_fecha_lbl and r_horario_lbl and r_inv_lbl and r_esp_lbl:
        y_top_val = r_fecha_lbl[0].y1 + 4
        y_base_val = r_fecha_lbl[0].y1 + 17

        page1.draw_rect(fitz.Rect(r_fecha_lbl[0].x0 - 2, y_top_val, r_horario_lbl[0].x0 - 15, y_top_val + 38), color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)
        page1.draw_rect(fitz.Rect(r_horario_lbl[0].x0 - 2, y_top_val, r_inv_lbl[0].x0 - 15, y_top_val + 38), color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)
        page1.draw_rect(fitz.Rect(r_inv_lbl[0].x0 - 2, y_top_val, r_esp_lbl[0].x0 - 15, y_top_val + 38), color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)
        page1.draw_rect(fitz.Rect(r_esp_lbl[0].x0 - 2, y_top_val, W * 0.94, y_top_val + 38), color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)

        page1.insert_text(fitz.Point(r_fecha_lbl[0].x0, y_base_val), fecha_evento, fontname=fname_bold, fontsize=11.5, color=COLOR_TEXT_BLACK)
        page1.insert_text(fitz.Point(r_horario_lbl[0].x0, y_base_val), horario, fontname=fname_bold, fontsize=11.5, color=COLOR_TEXT_BLACK)
        page1.insert_text(fitz.Point(r_inv_lbl[0].x0, y_base_val), invitados, fontname=fname_bold, fontsize=11.5, color=COLOR_TEXT_BLACK)

        for idx, lin in enumerate(espacio.split("\n")[:2]):
            page1.insert_text(fitz.Point(r_esp_lbl[0].x0, y_base_val + (idx * 14)), lin, fontname=fname_bold, fontsize=11.5, color=COLOR_TEXT_BLACK)

    # 3. Posicionamiento dinámico en 2 columnas independientes
    r_comida = page1.search_for("COMIDA")
    r_bebestibles = page1.search_for("BEBESTIBLES")
    r_valores = page1.search_for("VALORES")

    if r_comida and r_bebestibles and r_valores:
        rects_01 = [r for r in page1.search_for("01") if abs(r.y0 - r_comida[0].y0) < 15]
        rects_02 = [r for r in page1.search_for("02") if abs(r.y0 - r_bebestibles[0].y0) < 15]

        x_col1 = rects_01[0].x0 if rects_01 else (r_fecha_lbl[0].x0 if r_fecha_lbl else W * 0.068)
        x_col2 = rects_02[0].x0 if rects_02 else (r_bebestibles[0].x0 - 22)
        x_der = W * 0.931

        MARGEN_ENTRE_COLUMNAS = 28
        ancho_max_col1 = max(120.0, (x_col2 - MARGEN_ENTRE_COLUMNAS) - x_col1)
        ancho_max_col2 = max(120.0, x_der - (x_col2 + 46))

        y_inicio_secciones = r_comida[0].y1 + 8
        y_original_valores = r_valores[0].y0

        LIMITE_Y_PAGINA = H * 0.925
        ALTO_BLOQUE_PAGO = 145

        page1.draw_rect(fitz.Rect(0, y_inicio_secciones - 4, W, H), color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)

        doc_orig = fitz.open(stream=raw_pdf_bytes, filetype="pdf")
        r_total_orig = doc_orig[0].search_for("TOTAL EVENTO")[0]
        y_caja_negra_orig = r_total_orig.y0 - 17
        alto_bloque_pago_real = (H * 0.82) - y_caja_negra_orig

        def crear_nueva_pagina():
            nueva_p = doc.new_page(width=W, height=H)
            nueva_p.draw_rect(nueva_p.rect, color=COLOR_BG_CREAM, fill=COLOR_BG_CREAM)
            registrar_fuentes_en_pagina(nueva_p)
            return nueva_p

        def dibujar_bloque_comida(target_page, lista_items, y_start, es_primera_pagina=True):
            y_cursor = y_start
            if es_primera_pagina and formato_comida.strip():
                y_cursor += 12
                target_page.insert_text(
                    fitz.Point(x_col1, y_cursor),
                    " ".join(list(formato_comida.strip().upper())),
                    fontname=fname_reg,
                    fontsize=7.5,
                    color=COLOR_TEXT_GRAY,
                )
                y_cursor += 8

            pendientes = []
            items_validos_c = [
                c for c in lista_items
                if c.get("titulo", "").strip()
                or c.get("pildoras", "").strip()
                or c.get("descripcion", "").strip()
            ]

            for idx, item_c in enumerate(items_validos_c):
                modo = item_c.get("modo", "Cápsulas (variedades)")
                categoria = item_c.get("categoria", "").strip()
                tit = item_c.get("titulo", "").strip()
                pils = [p.strip() for p in item_c.get("pildoras", "").split(",") if p.strip()]
                desc = item_c.get("descripcion", "").strip()

                lineas_tit = envolver_texto(tit, font_obj_bold, 11.5, ancho_max_col1) if tit else []
                lineas_desc = envolver_texto(desc, font_obj_reg, 9.5, ancho_max_col1) if (modo != "Cápsulas (variedades)" and desc) else []

                # Cálculo de altura real antes de dibujar
                alt_est = 10
                if modo != "Cápsulas (variedades)" and categoria:
                    alt_est += 13
                alt_est += len(lineas_tit) * 15
                if modo == "Cápsulas (variedades)" and pils:
                    alt_est += 12 + (len(pils) // 2 + 1) * 20
                elif lineas_desc:
                    alt_est += 6 + (len(lineas_desc) * 13)
                alt_est += 12

                if y_cursor + alt_est < LIMITE_Y_PAGINA - 70:
                    # 1. Categoría opcional en modo descriptivo (ej. ENTRADA, FONDO)
                    if modo != "Cápsulas (variedades)" and categoria:
                        y_cursor += 12
                        target_page.insert_text(
                            fitz.Point(x_col1, y_cursor),
                            " ".join(list(categoria.upper())),
                            fontname=fname_bold,
                            fontsize=7.0,
                            color=COLOR_TEXT_GRAY,
                        )
                        y_cursor += 2

                    # 2. Título del plato en negrita
                    for l_tit in lineas_tit:
                        y_cursor += 15
                        target_page.insert_text(
                            fitz.Point(x_col1, y_cursor),
                            l_tit,
                            fontname=fname_bold,
                            fontsize=11.5,
                            color=COLOR_TEXT_BLACK,
                        )

                    # 3. Cápsulas O Descripción multilínea
                    if modo == "Cápsulas (variedades)" and pils:
                        y_cursor += 10
                        y_cursor = dibujar_pildoras(
                            target_page,
                            x_col1,
                            y_cursor,
                            ancho_max_col1,
                            pils,
                            font_obj_reg,
                            fname_reg,
                            9.5,
                            COLOR_BG_CREAM,
                        )
                    elif lineas_desc:
                        y_cursor += 13
                        for l_desc in lineas_desc:
                            target_page.insert_text(
                                fitz.Point(x_col1, y_cursor),
                                l_desc,
                                fontname=fname_reg,
                                fontsize=9.5,
                                color=COLOR_TEXT_BLACK,
                            )
                            y_cursor += 13
                        y_cursor -= 5

                    # 4. Línea divisoria sutil entre ítems
                    if idx < len(items_validos_c) - 1:
                        y_cursor += 10
                        target_page.draw_line(
                            fitz.Point(x_col1, y_cursor),
                            fitz.Point(x_col1 + ancho_max_col1, y_cursor),
                            color=COLOR_LINE_GRAY,
                            width=0.8,
                        )
                        y_cursor += 4
                else:
                    pendientes.extend(items_validos_c[idx:])
                    break

            return y_cursor, pendientes

        def dibujar_bloque_bebestibles(target_page, lista_items, y_start):
            y_cursor = y_start + 4
            pendientes = []
            items_validos_b = [b for b in lista_items if b["cant"].strip() or b["titulo"].strip() or b["desc"].strip()]

            for idx, item_b in enumerate(items_validos_b):
                cant_str = item_b["cant"].strip()
                tit_b = item_b["titulo"].strip()
                desc_b = item_b["desc"].strip()

                lineas_tb = envolver_texto(tit_b, font_obj_bold, 10.0, ancho_max_col2) if tit_b else []
                lineas_db = envolver_texto(desc_b, font_obj_reg, 9.8, ancho_max_col2) if desc_b else []
                alt_b_est = max(28, (len(lineas_tb) + len(lineas_db)) * 13 + 8)

                if y_cursor + alt_b_est < LIMITE_Y_PAGINA - 70:
                    target_page.insert_text(
                        fitz.Point(x_col2, y_cursor + 21),
                        cant_str,
                        fontname=fname_disp,
                        fontsize=20,
                        color=COLOR_TEXT_BLACK,
                    )
                    y_txt = y_cursor + 12
                    for l_tb in lineas_tb:
                        target_page.insert_text(
                            fitz.Point(x_col2 + 46, y_txt),
                            l_tb,
                            fontname=fname_bold,
                            fontsize=10.0,
                            color=COLOR_TEXT_BLACK,
                        )
                        y_txt += 13
                    for l_db in lineas_db:
                        target_page.insert_text(
                            fitz.Point(x_col2 + 46, y_txt),
                            l_db,
                            fontname=fname_reg,
                            fontsize=9.8,
                            color=COLOR_TEXT_BLACK,
                        )
                        y_txt += 13

                    y_cursor = max(y_cursor + 27, y_txt - 4)
                    if idx < len(items_validos_b) - 1:
                        y_cursor += 8
                        target_page.draw_line(
                            fitz.Point(x_col2, y_cursor),
                            fitz.Point(x_der, y_cursor),
                            color=COLOR_LINE_GRAY,
                            width=0.8,
                        )
                        y_cursor += 6
                else:
                    pendientes.extend(items_validos_b[idx:])
                    break

            return y_cursor, pendientes

        y_c, comidas_restantes = dibujar_bloque_comida(page1, st.session_state.comidas, y_inicio_secciones, es_primera_pagina=True)
        y_b, bebestibles_restantes = dibujar_bloque_bebestibles(page1, st.session_state.bebestibles, y_inicio_secciones)
        y_max_p1 = max(y_c, y_b)

        es_modo_pp = (modo_cierre != "Total Evento (Tradicional)")
        filas_valores = []
        for v in items_validos:
            es_item_pp = v.get("por_persona", False)
            if es_item_pp:
                monto_pp_item = int(round(v["monto"] / num_personas))
                filas_valores.append((v["concepto"].strip(), v["nota"].strip(), f"{formato_clp(monto_pp_item)} p/p"))
            else:
                filas_valores.append((v["concepto"].strip(), v["nota"].strip(), formato_clp(v["monto"])))

        if not es_modo_pp and incluir_propina:
            filas_valores.append(("Propina sugerida 10%", "", formato_clp(monto_propina)))

        alto_tabla_val = 35 + (len(filas_valores) * 28)
        alto_obs_est = (len(envolver_texto(observaciones.strip(), font_obj_reg, 9.5, x_der - x_col1)) * 13 + 30) if observaciones.strip() else 0

        def render_seccion_valores(target_page, y_start):
            target_page.show_pdf_page(fitz.Rect(0, y_start - 4, W, y_start + 28), doc_orig, 0, clip=fitz.Rect(0, y_original_valores - 4, W, y_original_valores + 28))
            y_f = y_start + r_valores[0].height + 30
            for idx, (concepto, nota, monto_texto) in enumerate(filas_valores):
                target_page.insert_text(fitz.Point(x_col1, y_f), concepto, fontname=fname_reg, fontsize=10.5, color=COLOR_TEXT_BLACK)
                if nota:
                    target_page.insert_text(fitz.Point(x_col1 + font_obj_reg.text_length(concepto + " ", fontsize=10.5), y_f), nota, fontname=fname_reg, fontsize=10.5, color=COLOR_TEXT_GRAY)
                insertar_texto_derecha(target_page, x_der, y_f, monto_texto, font_obj_bold, fname_bold, 11, COLOR_TEXT_BLACK)
                if idx < len(filas_valores) - 1:
                    target_page.draw_line(fitz.Point(x_col1, y_f + 10), fitz.Point(x_der, y_f + 10), color=COLOR_LINE_GRAY, width=0.8)
                y_f += 28
            return y_f

        def render_bloque_pago(target_page, y_top):
            target_page.show_pdf_page(fitz.Rect(0, y_top, W, y_top + alto_bloque_pago_real), doc_orig, 0, clip=fitz.Rect(0, y_caja_negra_orig, W, H * 0.82))
            offset = y_top - y_caja_negra_orig

            rect_interior_caja = fitz.Rect(x_col1 - 20, y_top + 2, x_der + 20, y_top + (r_total_orig.y1 - r_total_orig.y0) + 30)
            target_page.draw_rect(rect_interior_caja, color=COLOR_BG_BLACK, fill=COLOR_BG_BLACK)

            y_texto_base = r_total_orig.y1 + offset + 3
            nota_cierre = nota_total_gris.strip()
            nota_fijos = nota_fijos_gris.strip()

            if not es_modo_pp:
                lbl_total = "TOTAL EVENTO"
                x_lbl_tot = x_col1 + 10
                target_page.insert_text(fitz.Point(x_lbl_tot, y_texto_base - 3), lbl_total, fontname=fname_bold, fontsize=11.5, color=COLOR_WHITE)
                if nota_cierre:
                    ancho_lbl = font_obj_bold.text_length(lbl_total + "  ", fontsize=11.5)
                    target_page.insert_text(fitz.Point(x_lbl_tot + ancho_lbl, y_texto_base - 3), nota_cierre, fontname=fname_reg, fontsize=10.0, color=COLOR_HEADER_META)
                insertar_texto_derecha(target_page, x_der - 16, y_texto_base, formato_clp(total_evento), font_obj_disp, fname_disp, 22, COLOR_GOLD)
            else:
                lbl_pp = "VALOR POR PERSONA"
                x_lbl_pp = x_col1 + 10
                target_page.insert_text(fitz.Point(x_lbl_pp, y_texto_base - 9), lbl_pp, fontname=fname_bold, fontsize=9.0, color=COLOR_WHITE)
                if nota_cierre:
                    ancho_lbl_pp = font_obj_bold.text_length(lbl_pp + " ", fontsize=9.0)
                    target_page.insert_text(fitz.Point(x_lbl_pp + ancho_lbl_pp, y_texto_base - 9), nota_cierre, fontname=fname_reg, fontsize=8.5, color=COLOR_HEADER_META)

                txt_pp = f"{formato_clp(valor_x_persona)} p/p"
                target_page.insert_text(fitz.Point(x_lbl_pp, y_texto_base + 10), txt_pp, fontname=fname_disp, fontsize=15.5, color=COLOR_GOLD)

                if costos_fijos_total > 0:
                    x_centro = W * 0.46
                    lbl_fijos = "GASTOS FIJOS"
                    target_page.insert_text(fitz.Point(x_centro, y_texto_base - 9), lbl_fijos, fontname=fname_bold, fontsize=8.5, color=COLOR_HEADER_META)
                    if nota_fijos:
                        ancho_lbl_fijos = font_obj_bold.text_length(lbl_fijos + " ", fontsize=8.5)
                        target_page.insert_text(fitz.Point(x_centro + ancho_lbl_fijos, y_texto_base - 9), nota_fijos, fontname=fname_reg, fontsize=8.0, color=COLOR_HEADER_META)
                    target_page.insert_text(fitz.Point(x_centro, y_texto_base + 10), formato_clp(costos_fijos_total), fontname=fname_disp, fontsize=14, color=COLOR_WHITE)

                if incluir_propina:
                    insertar_texto_derecha(target_page, x_der - 16, y_texto_base - 9, "PROPINA TOTAL SUGERIDA", font_obj_bold, fname_bold, 8.5, COLOR_HEADER_META)
                    insertar_texto_derecha(target_page, x_der - 16, y_texto_base + 10, formato_clp(monto_propina), font_obj_disp, fname_disp, 15.5, COLOR_WHITE)
                else:
                    insertar_texto_derecha(target_page, x_der - 16, y_texto_base + 3, f"{num_personas} INVITADOS", font_obj_disp, fname_disp, 13.5, COLOR_WHITE)

        hay_desborde_items = bool(comidas_restantes or bebestibles_restantes)
        cabe_todo_en_p1 = (not hay_desborde_items) and ((y_max_p1 + alto_tabla_val + alto_obs_est + ALTO_BLOQUE_PAGO) < LIMITE_Y_PAGINA)

        if cabe_todo_en_p1:
            y_val_p1 = max(y_original_valores, y_max_p1 + 14)
            y_fin_val_p1 = render_seccion_valores(page1, y_val_p1)
            y_obs_p1 = y_fin_val_p1 + 6
            if observaciones.strip():
                page1.insert_text(fitz.Point(x_col1, y_obs_p1), "OBSERVACIONES", fontname=fname_bold, fontsize=9.0, color=COLOR_TEXT_GRAY)
                y_obs_p1 += 12
                for l_obs in envolver_texto(observaciones.strip(), font_obj_reg, 9.5, x_der - x_col1):
                    page1.insert_text(fitz.Point(x_col1, y_obs_p1), l_obs, fontname=fname_reg, fontsize=9.5, color=COLOR_TEXT_BLACK)
                    y_obs_p1 += 13
                y_obs_p1 += 8
            render_bloque_pago(page1, max(y_obs_p1 + 6, y_caja_negra_orig + (y_val_p1 - y_original_valores)))
            page1.show_pdf_page(fitz.Rect(0, H * 0.945, W, H), doc_orig, 0, clip=fitz.Rect(0, H * 0.945, W, H))

        else:
            page1.show_pdf_page(fitz.Rect(0, H * 0.945, W, H), doc_orig, 0, clip=fitz.Rect(0, H * 0.945, W, H))

            page2 = crear_nueva_pagina()
            y_p2 = 45

            if hay_desborde_items:
                y_c2, _ = dibujar_bloque_comida(page2, comidas_restantes, y_p2, es_primera_pagina=False)
                y_b2, _ = dibujar_bloque_bebestibles(page2, bebestibles_restantes, y_p2)
                y_p2 = max(y_c2, y_b2) + 16

            cabe_todo_en_p2 = (y_p2 + alto_tabla_val + alto_obs_est + ALTO_BLOQUE_PAGO) < LIMITE_Y_PAGINA

            if cabe_todo_en_p2:
                y_fin_val_p2 = render_seccion_valores(page2, y_p2)
                y_obs_p2 = y_fin_val_p2 + 6
                if observaciones.strip():
                    page2.insert_text(fitz.Point(x_col1, y_obs_p2), "OBSERVACIONES", fontname=fname_bold, fontsize=9.0, color=COLOR_TEXT_GRAY)
                    y_obs_p2 += 12
                    for l_obs in envolver_texto(observaciones.strip(), font_obj_reg, 9.5, x_der - x_col1):
                        page2.insert_text(fitz.Point(x_col1, y_obs_p2), l_obs, fontname=fname_reg, fontsize=9.5, color=COLOR_TEXT_BLACK)
                        y_obs_p2 += 13
                    y_obs_p2 += 10
                render_bloque_pago(page2, max(y_obs_p2 + 8, y_caja_negra_orig))
                page2.show_pdf_page(fitz.Rect(0, H * 0.945, W, H), doc_orig, 0, clip=fitz.Rect(0, H * 0.945, W, H))

            else:
                y_fin_val_p2 = render_seccion_valores(page2, y_p2)
                page2.show_pdf_page(fitz.Rect(0, H * 0.945, W, H), doc_orig, 0, clip=fitz.Rect(0, H * 0.945, W, H))

                page3 = crear_nueva_pagina()
                y_p3 = 50

                if observaciones.strip():
                    page3.insert_text(fitz.Point(x_col1, y_p3), "OBSERVACIONES", fontname=fname_bold, fontsize=10.0, color=COLOR_TEXT_GRAY)
                    y_p3 += 16
                    for l_obs in envolver_texto(observaciones.strip(), font_obj_reg, 9.8, x_der - x_col1):
                        page3.insert_text(fitz.Point(x_col1, y_p3), l_obs, fontname=fname_reg, fontsize=9.8, color=COLOR_TEXT_BLACK)
                        y_p3 += 14
                    y_p3 += 20

                render_bloque_pago(page3, max(y_p3 + 10, 220))
                page3.show_pdf_page(fitz.Rect(0, H * 0.945, W, H), doc_orig, 0, clip=fitz.Rect(0, H * 0.945, W, H))

        doc_orig.close()

    pdf_out = io.BytesIO()
    doc.save(pdf_out)

    with col_preview:
        st.subheader("Vista Previa en Tiempo Real")
        sufijo_archivo = "Total" if not es_modo_pp else "PorPersona"
        st.download_button(
            "Descargar Cotización en PDF",
            data=pdf_out.getvalue(),
            file_name=f"Cotizacion_El_Bajo_{num_cotizacion.strip('[]')}_{sufijo_archivo}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

        for num_p, p in enumerate(doc):
            pix = p.get_pixmap(dpi=150)
            st.caption(f"Página {num_p + 1}")
            st.image(pix.tobytes("png"), use_container_width=True)

    doc.close()
else:
    with col_preview:
        st.info("Sube el archivo PDF original en el menú izquierdo para comenzar.")