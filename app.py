import streamlit as st
import pandas as pd
from core.validator import load_and_merge_sheets, validate_and_clean_data
from core.rule_engine import (
    aggregate_bim_components, join_tables, generate_boq_dataframe,
    build_hierarchy_keys, get_candidates_after_filter, filter_by_hierarchy,
    get_components_for_row, _find_room_column
)
from core.exporter import reorder_and_clean, to_excel_bytes


def check_password():
    """Simple password gate for shared testing environment."""
    if st.session_state.get("password_correct"):
        return

    st.markdown(
        "<div style='text-align:center;padding:80px 0 24px'>"
        "<h1 style='font-size:2rem'>🔒 SpaceCube BIM 算量中台</h1>"
        "<p style='color:#94A3B8'>请输入访问密码</p></div>",
        unsafe_allow_html=True,
    )
    pwd = st.text_input("密码", type="password", label_visibility="collapsed")
    if pwd:
        if pwd == st.secrets["APP_PASSWORD"]:
            st.session_state.password_correct = True
            st.rerun()
        else:
            st.error("密码错误，请重试")
    st.stop()


def read_uploaded_file(uploaded_file):
    if uploaded_file is None:
        return None
    if uploaded_file.name.endswith(('.xlsx', '.xls')):
        return pd.read_excel(uploaded_file)
    else:
        return pd.read_csv(uploaded_file)


def highlight_conflicts(df_boq: pd.DataFrame, df_joined: pd.DataFrame):
    empty_detail = df_boq['清单详细描述'].fillna('').astype(str).str.strip() == ''
    has_material_practice = df_joined.get('材料做法', pd.Series('', index=df_joined.index)).fillna('').astype(str).str.strip() != ''
    unmatched_method = empty_detail & has_material_practice

    rule_fields = ['测算明细（工程）', '测算明细（材料）', '物资分类', '物资品牌',
                   '产品名称', '关键字', '专业分类', '科目']
    any_rule_empty = pd.Series(False, index=df_boq.index)
    for fld in rule_fields:
        if fld in df_boq.columns:
            any_rule_empty = any_rule_empty | (df_boq[fld].fillna('').astype(str).str.strip() == '')
    has_method_name = df_joined.get('做法名称', pd.Series('', index=df_joined.index)).fillna('').astype(str).str.strip() != ''
    unmatched_rule = any_rule_empty & has_method_name

    def apply_style(row):
        styles = [''] * len(row)
        row_idx = row.name
        if unmatched_method.get(row_idx, False):
            styles[df_boq.columns.get_loc('清单详细描述')] = 'background-color: #FF6B6B; color: white; font-weight: bold'
        if unmatched_rule.get(row_idx, False):
            for fld in rule_fields:
                if fld in df_boq.columns:
                    styles[df_boq.columns.get_loc(fld)] = 'background-color: #FFD93D; color: #333'
        return styles

    return df_boq.style.apply(apply_style, axis=1)


def show_hierarchy_browser(df_boq, df_bim):
    buildings, levels, units, rooms = build_hierarchy_keys(df_boq)
    room_col_name = _find_room_column(df_boq) or '所属房间名称'

    col1, col2, col3, col4 = st.columns(4)

    if 'h_building' not in st.session_state:
        st.session_state['h_building'] = ['全部']
    if 'h_level' not in st.session_state:
        st.session_state['h_level'] = ['全部']
    if 'h_unit' not in st.session_state:
        st.session_state['h_unit'] = ['全部']
    if 'h_room' not in st.session_state:
        st.session_state['h_room'] = ['全部']

    with col1:
        sel_building = st.multiselect("🏢 楼栋", buildings, default=['全部'], key='h_building')
    with col2:
        level_candidates, _, _ = get_candidates_after_filter(df_boq, sel_building, None, None)
        levels_from = level_candidates if level_candidates else ['全部']
        cur_level = st.session_state.get('h_level', ['全部'])
        if cur_level and '全部' not in cur_level and cur_level[0] not in levels_from:
            st.session_state['h_level'] = ['全部']
        sel_level = st.multiselect("📏 楼层", levels_from, key='h_level')
    with col3:
        _, unit_candidates, _ = get_candidates_after_filter(df_boq, sel_building, sel_level, None)
        units_from = unit_candidates if unit_candidates else ['全部']
        cur_unit = st.session_state.get('h_unit', ['全部'])
        if cur_unit and '全部' not in cur_unit and cur_unit[0] not in units_from:
            st.session_state['h_unit'] = ['全部']
        sel_unit = st.multiselect("🚪 户号", units_from, key='h_unit')
    with col4:
        _, _, room_candidates = get_candidates_after_filter(df_boq, sel_building, sel_level, sel_unit)
        rooms_from = room_candidates if room_candidates else ['全部']
        cur_room = st.session_state.get('h_room', ['全部'])
        if cur_room and '全部' not in cur_room and cur_room[0] not in rooms_from:
            st.session_state['h_room'] = ['全部']
        sel_room = st.multiselect("🛁 房间", rooms_from, key='h_room')

    df_filtered = filter_by_hierarchy(df_boq, sel_building, sel_level, sel_unit, sel_room)
    total_price = df_filtered['价格'].sum()

    st.caption(f"📋 {len(df_filtered)} 条清单项  |  💰 合计 ¥{total_price:,.2f}")

    header_cols = st.columns([1.2, 1, 1, 1, 6])
    header_cols[0].markdown("**清单名称**")
    header_cols[1].markdown("**工程量**")
    header_cols[2].markdown("**综合单价**")
    header_cols[3].markdown("**价格**")
    header_cols[4].markdown("**构件明细**")

    for _, row in df_filtered.iterrows():
        cols = st.columns([1.2, 1, 1, 1, 6])
        cols[0].write(row.get('清单名称', ''))
        cols[1].write(f"{row.get('工程量', '')} {row.get('单位', '')}")
        cols[2].write(f"¥{row.get('综合单价', 0):,.2f}")
        cols[3].write(f"¥{row.get('价格', 0):,.2f}")
        with cols[4]:
            components = get_components_for_row(df_bim, row, room_col_name)
            if len(components) > 0:
                qty_cols = [c for c in components.columns if any(kw in str(c) for kw in ['面积', '个数', '体积', '长度'])]
                priority_cols = ['楼栋', '标高', '户号']
                if room_col_name in components.columns:
                    priority_cols.append(room_col_name)
                priority_cols.extend(['族名称', '类型名称', '材料做法'])
                priority_cols.extend(qty_cols)
                ordered_front = []
                for col in priority_cols:
                    if col in components.columns and col not in ordered_front:
                        ordered_front.append(col)
                remaining_cols = [c for c in components.columns if c not in ordered_front]
                comp_cols = ordered_front + remaining_cols

                with st.expander(f"明细（{len(components)}）"):
                    st.dataframe(components[comp_cols], use_container_width=True, hide_index=True)
            else:
                st.caption("未找到原始构件数据")


def main():
    st.set_page_config(page_title="SpaceCube BIM算量中台", page_icon="🧊", layout="wide")
    check_password()

    st.markdown("""
    <style>
    /* ---- Blueprint Studio Theme ---- */
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Inter:wght@300;400;500;600;700&display=swap');

    :root {
        --bg-primary: #0b0f19;
        --bg-card: #1a1f2e;
        --border-color: #2d3748;
        --accent-blue: #3b82f6;
        --accent-cyan: #06b6d4;
        --success: #10b981;
        --warning: #f59e0b;
        --grid-color: rgba(59, 130, 246, 0.04);
    }

    /* Blueprint grid background */
    .stApp {
        background: var(--bg-primary);
    }
    .stApp::before {
        content: '';
        position: fixed;
        top: 0; left: 0; right: 0; bottom: 0;
        background-image:
            linear-gradient(var(--grid-color) 1px, transparent 1px),
            linear-gradient(90deg, var(--grid-color) 1px, transparent 1px);
        background-size: 48px 48px;
        pointer-events: none;
        z-index: 0;
    }
    .stApp > header { z-index: 1; position: relative; }
    .stApp > .block-container { z-index: 1; position: relative; }

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, sans-serif;
    }
    h1, h2, h3, h4 { font-weight: 600; letter-spacing: -0.02em; }
    h1 {
        font-size: 1.75rem !important;
        background: linear-gradient(135deg, #ffffff 0%, #06b6d4 100%) !important;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        background-clip: text !important;
    }
    h2 { font-size: 1.15rem !important; color: #E2E8F0 !important; }
    h3 { font-size: 1.02rem !important; color: #94A3B8 !important; }

    /* Section title with left accent bar */
    .section-label {
        font-size: 1.05rem; font-weight: 600; color: #E2E8F0;
        padding-left: 14px; border-left: 3px solid var(--accent-blue);
        margin-bottom: 1rem;
    }

    /* Upload zone cards */
    .upload-card-wrapper {
        background: var(--bg-card);
        border: 1px solid var(--border-color);
        border-radius: 16px;
        padding: 16px 18px 14px;
        margin-bottom: 16px;
        position: relative;
        overflow: hidden;
        transition: border-color 0.3s ease, box-shadow 0.3s ease;
    }
    .upload-card-wrapper::before {
        content: '';
        position: absolute;
        top: 0; left: 0; right: 0;
        height: 3px;
        background: linear-gradient(90deg, var(--accent-blue), var(--accent-cyan));
        opacity: 0;
        transition: opacity 0.3s ease;
    }
    .upload-card-wrapper:hover {
        border-color: var(--accent-blue);
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.25);
    }
    .upload-card-wrapper:hover::before { opacity: 1; }
    .upload-card-wrapper > [data-testid="stVerticalBlock"] {
        margin-top: 0 !important;
        padding-top: 0 !important;
        gap: 8px !important;
    }
    .upload-card-wrapper > [data-testid="stVerticalBlock"] > div {
        margin-top: 0 !important;
        margin-bottom: 0 !important;
    }
    .upload-card-wrapper [data-testid="stFileUploader"] {
        border: 2px dashed var(--border-color) !important;
        border-radius: 10px !important;
        padding: 1rem 1.2rem !important;
        background: rgba(15, 23, 42, 0.5) !important;
    }

    /* Card status badge */
    .card-status-badge {
        display: inline-block;
        padding: 3px 12px;
        border-radius: 20px;
        font-size: 12px;
        font-weight: 500;
        margin-bottom: 8px;
    }
    .status-done { background: rgba(16, 185, 129, 0.15); color: var(--success); }
    .status-optional { background: rgba(139, 92, 246, 0.15); color: #a78bfa; }

    /* Card icon */
    .card-icon-block {
        width: 40px; height: 40px;
        border-radius: 10px;
        display: inline-flex; align-items: center; justify-content: center;
        font-size: 20px; margin-right: 10px; flex-shrink: 0;
    }
    .card-icon-blue   { background: rgba(59, 130, 246, 0.15); }
    .card-icon-orange { background: rgba(245, 158, 11, 0.15); }
    .card-icon-green  { background: rgba(16, 185, 129, 0.15); }
    .card-icon-purple { background: rgba(139, 92, 246, 0.15); }

    /* Generate banner */
    .generate-banner {
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(6, 182, 212, 0.1) 100%);
        border: 1px solid rgba(59, 130, 246, 0.3);
        border-radius: 16px;
        padding: 20px 28px;
        margin: 24px 0;
        display: flex; align-items: center; justify-content: space-between;
    }
    .generate-banner-left { display: flex; align-items: center; gap: 16px; }
    .generate-banner-icon {
        width: 52px; height: 52px;
        background: linear-gradient(135deg, var(--accent-blue), var(--accent-cyan));
        border-radius: 14px;
        display: flex; align-items: center; justify-content: center;
        font-size: 26px;
        box-shadow: 0 4px 20px rgba(59, 130, 246, 0.3);
    }
    .generate-banner-text h3 { font-size: 16px; font-weight: 600; color: #F1F5F9; margin: 0 0 2px; }
    .generate-banner-text p  { font-size: 13px; color: #94A3B8; margin: 0; }

    /* Primary button */
    .stButton > button {
        background: linear-gradient(135deg, var(--accent-blue) 0%, var(--accent-cyan) 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 0.7rem 2rem !important;
        font-weight: 600 !important;
        font-size: 1rem !important;
        letter-spacing: 0.01em;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
        box-shadow: 0 0 20px rgba(59, 130, 246, 0.25);
    }
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 30px rgba(59, 130, 246, 0.45);
    }
    .stButton > button:active { transform: translateY(0); }

    /* Download button - amber accent */
    .stDownloadButton > button {
        background: transparent !important;
        border: 1.5px solid var(--warning) !important;
        color: var(--warning) !important;
        border-radius: 10px !important;
        padding: 0.6rem 2rem !important;
        font-weight: 600 !important;
        transition: background 0.2s ease, box-shadow 0.2s ease;
    }
    .stDownloadButton > button:hover {
        background: rgba(245, 158, 11, 0.12) !important;
        box-shadow: 0 0 24px rgba(245, 158, 11, 0.25);
    }

    /* Expander styling */
    [data-testid="stExpander"] {
        border: 1px solid var(--border-color) !important;
        border-radius: 8px !important;
        background: rgba(30, 41, 59, 0.4) !important;
    }

    /* Success / info / warning boxes */
    [data-baseweb="notification"] {
        border-radius: 8px !important;
        border-left: 3px solid !important;
    }

    /* Dataframe tables */
    [data-testid="stDataFrame"] {
        border: 1px solid var(--border-color) !important;
        border-radius: 8px !important;
        overflow: visible;
    }
    [data-testid="stDataFrame"] table tbody tr:nth-child(even) {
        background: rgba(255, 255, 255, 0.02);
    }
    [data-testid="stDataFrame"] table tbody tr:hover {
        background: rgba(59, 130, 246, 0.08);
    }

    /* Divider elegance */
    hr {
        border-color: #1E293B !important;
        margin: 1.5rem 0 !important;
    }

    /* Multiselect tags */
    [data-baseweb="tag"] {
        background: #1E3A5F !important;
        border-radius: 6px !important;
        font-weight: 500;
        font-size: 0.8rem;
    }

    /* Metric numbers use monospace */
    .st-emotion-cache-1wmy9hl, .st-emotion-cache-1xarl3l {
        font-family: 'JetBrains Mono', 'Cascadia Code', monospace;
    }

    /* Scrollbar */
    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: #0F172A; }
    ::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #475569; }

    /* Fade-in sections */
    .upload-card-wrapper { animation: fadeUp 0.45s ease forwards; }
    .upload-card-wrapper:nth-child(1) { animation-delay: 0.05s; }
    .upload-card-wrapper:nth-child(2) { animation-delay: 0.15s; }
    .upload-card-wrapper:nth-child(3) { animation-delay: 0.25s; }
    .upload-card-wrapper:nth-child(4) { animation-delay: 0.35s; }
    @keyframes fadeUp {
        from { opacity: 0; transform: translateY(10px); }
        to   { opacity: 1; transform: translateY(0); }
    }
    </style>
    """, unsafe_allow_html=True)

    st.title("SpaceCube BIM 算量中台")
    st.caption("智能工程量计算与管理平台 · v1.0 MVP")
    st.markdown("---")

    bim_file = None
    material_file = None
    method_file = None
    rule_file = None

    st.markdown('<p class="section-label">数据导入</p>', unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        with st.container():
            st.markdown('<span class="card-icon-block card-icon-blue" style="display:inline-flex;">📊</span> <strong style="display:inline;font-size:15px;">表A: BIM构件明细表</strong>', unsafe_allow_html=True)
            bim_file = st.file_uploader("上传 Revit 导出的构件明细表 (Excel 多 Sheet / CSV)", type=['xlsx', 'xls', 'csv'], key='bim')
            if bim_file:
                st.markdown('<span class="card-status-badge status-done">✓ 已上传</span>', unsafe_allow_html=True)
                st.caption(f"📄 {bim_file.name}")
                with st.expander("🔍 预览 BIM 构件明细表", expanded=False):
                    bim_ext = bim_file.name.split('.')[-1].lower()
                    df_bim_preview = load_and_merge_sheets(bim_file, bim_ext)
                    st.caption(f"共 {len(df_bim_preview)} 条  |  列数: {len(df_bim_preview.columns)}  |  列名: {', '.join(df_bim_preview.columns.tolist())}")
                    st.dataframe(df_bim_preview.head(200))
    with col2:
        with st.container():
            st.markdown('<span class="card-icon-block card-icon-orange" style="display:inline-flex;">📋</span> <strong style="display:inline;font-size:15px;">表B: 材料表</strong>', unsafe_allow_html=True)
            material_file = st.file_uploader("上传材料基础主数据", type=['xlsx', 'xls', 'csv'], key='material')
            if material_file:
                st.markdown('<span class="card-status-badge status-done">✓ 已上传</span>', unsafe_allow_html=True)
                st.caption(f"📄 {material_file.name}")
                with st.expander("🔍 预览 材料表", expanded=False):
                    df_mat_preview = read_uploaded_file(material_file)
                    st.caption(f"共 {len(df_mat_preview)} 条  |  列名: {', '.join(df_mat_preview.columns.tolist())}")
                    st.dataframe(df_mat_preview.head(200))

    col3, col4 = st.columns(2)
    with col3:
        with st.container():
            st.markdown('<span class="card-icon-block card-icon-green" style="display:inline-flex;">🔧</span> <strong style="display:inline;font-size:15px;">表C: 材料做法表</strong>', unsafe_allow_html=True)
            method_file = st.file_uploader("上传分层做法字典", type=['xlsx', 'xls', 'csv'], key='method')
            if method_file:
                st.markdown('<span class="card-status-badge status-done">✓ 已上传</span>', unsafe_allow_html=True)
                st.caption(f"📄 {method_file.name}")
                with st.expander("🔍 预览 材料做法表", expanded=False):
                    df_method_preview = read_uploaded_file(method_file)
                    st.caption(f"共 {len(df_method_preview)} 条  |  列名: {', '.join(df_method_preview.columns.tolist())}")
                    st.dataframe(df_method_preview.head(200))
    with col4:
        with st.container():
            st.markdown('<span class="card-icon-block card-icon-purple" style="display:inline-flex;">📐</span> <strong style="display:inline;font-size:15px;">表D: 做法分类规则表</strong>', unsafe_allow_html=True)
            rule_file = st.file_uploader("编码/科目/品牌分类 (选传)", type=['xlsx', 'xls', 'csv'], key='rule')
            if rule_file:
                st.markdown('<span class="card-status-badge status-done">✓ 已上传</span>', unsafe_allow_html=True)
                st.caption(f"📄 {rule_file.name}")
                with st.expander("🔍 预览 做法分类规则表", expanded=False):
                    df_rule_preview = read_uploaded_file(rule_file)
                    st.caption(f"共 {len(df_rule_preview)} 条  |  列名: {', '.join(df_rule_preview.columns.tolist())}")
                    st.dataframe(df_rule_preview.head(200))
            else:
                st.markdown('<span class="card-status-badge status-optional">○ 可选</span>', unsafe_allow_html=True)

    st.markdown("---")

    required_uploaded = all([bim_file, material_file, method_file])
    if not required_uploaded:
        missing = []
        if not bim_file: missing.append("BIM 构件明细表")
        if not material_file: missing.append("材料表")
        if not method_file: missing.append("材料做法表")
        st.info(f"上传全部必传源表以启用算量引擎。当前缺失: {', '.join(missing)}")
        return

    st.markdown("""
    <div class="generate-banner">
        <div class="generate-banner-left">
            <div class="generate-banner-icon">⚡</div>
            <div class="generate-banner-text">
                <h3>一键生成工程量清单</h3>
                <p>所有必需数据已就绪，点击生成完整的工程量计算结果</p>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    col_gen, _ = st.columns([1, 2])
    with col_gen:
        if st.button("🚀 生成工程量清单", type="primary", use_container_width=True):
            with st.spinner("正在读取并处理数据，请稍候..."):
                bim_ext = bim_file.name.split('.')[-1].lower()
                df_bim_raw = load_and_merge_sheets(bim_file, bim_ext)
                is_valid, warnings, df_bim_clean = validate_and_clean_data(df_bim_raw)
                if not is_valid:
                    st.error("数据处理发生严重错误，已中止。")
                    return

                df_material = read_uploaded_file(material_file)
                df_method = read_uploaded_file(method_file)
                df_rule = read_uploaded_file(rule_file) if rule_file else pd.DataFrame()

                df_agg, quantity_cols = aggregate_bim_components(df_bim_clean)
                df_joined = join_tables(df_agg, df_material, df_method, df_rule)
                df_boq = generate_boq_dataframe(df_joined, quantity_cols)

                st.session_state['df_boq'] = df_boq
                st.session_state['df_bim_clean'] = df_bim_clean
                st.session_state['df_joined'] = df_joined
                st.session_state['warnings'] = warnings
                st.session_state['df_rule'] = df_rule
                for k in ['h_building', 'h_level', 'h_unit', 'h_room']:
                    st.session_state[k] = ['全部']

    if 'df_boq' in st.session_state and 'df_bim_clean' in st.session_state:
        df_boq = st.session_state['df_boq']
        df_bim_clean = st.session_state['df_bim_clean']
        df_joined = st.session_state['df_joined']
        warnings = st.session_state['warnings']
        df_rule = st.session_state['df_rule']

        st.success(f"✅ 已生成 {len(df_boq)} 条清单项，覆盖 {df_boq['楼栋'].nunique() if '楼栋' in df_boq.columns else 0} 栋 / {df_boq['标高'].nunique() if '标高' in df_boq.columns else 0} 层 / {df_boq['户号'].nunique() if '户号' in df_boq.columns else 0} 户")

        if warnings:
            with st.expander("👀 查看数据校验提示 (点击展开)"):
                for w in warnings:
                    st.warning(w)

        st.markdown("---")
        st.markdown("### 📊 分层汇总浏览")
        st.caption("按楼栋 → 楼层 → 户 → 房间逐级筛选，可同时多选；区域固定高度，构件列按列表展开查看")
        with st.container(height=720, border=True):
            show_hierarchy_browser(df_boq, df_bim_clean)

        st.markdown("---")
        st.markdown("### 📄 平表视图")
        st.caption("完整 25 列 · 冲突高亮 · Excel 导出")

        unmatched = df_joined[df_joined['做法名称'].isna() & (df_joined['材料做法'].notna())]
        if len(unmatched) > 0:
            st.warning(f"⚠️ 有 {len(unmatched['材料做法'].dropna().unique())} 个材料做法在材料做法表中未找到匹配。")

        unmatched_rule = df_joined[df_joined.get('测算明细（工程）', pd.Series(dtype=object)).isna() & df_joined['做法名称'].notna()]
        if len(unmatched_rule) > 0 and not df_rule.empty:
            st.warning(f"⚠️ 有 {len(unmatched_rule['做法名称'].dropna().unique())} 个做法在分类规则表中未找到匹配。")

        st.caption("🔴 红色 = 材料做法未匹配  |  🟡 黄色 = 分类规则未匹配")
        df_boq_display = reorder_and_clean(df_boq)
        styled_boq = highlight_conflicts(df_boq_display, df_joined)
        st.dataframe(styled_boq, use_container_width=True)

        excel_bytes = to_excel_bytes(df_boq)
        st.download_button(
            label="📥 下载工程量清单 (Excel)",
            data=excel_bytes,
            file_name="工程量清单.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )


if __name__ == "__main__":
    main()
