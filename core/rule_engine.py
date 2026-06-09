import pandas as pd
import numpy as np


def _find_building_column(df: pd.DataFrame) -> str | None:
    candidates = ['楼栋', '楼栋号', '楼号', '栋号', 'Building']
    for c in candidates:
        if c in df.columns:
            return c
    for c in df.columns:
        col_str = str(c).lower()
        if '楼栋' in col_str or '楼号' in col_str or '栋号' in col_str or '栋' in col_str or 'building' in col_str:
            return c
    return None


def _find_level_column(df: pd.DataFrame) -> str | None:
    candidates = ['标高', 'Level', '基准楼层', '楼层']
    for c in candidates:
        if c in df.columns:
            return c
    for c in df.columns:
        col_str = str(c).lower()
        if '标高' in col_str or 'level' in col_str or '楼层' in col_str:
            return c
    return None


def _find_unit_column(df: pd.DataFrame) -> str | None:
    candidates = ['户号', '分户号', '户', 'Unit']
    for c in candidates:
        if c in df.columns:
            return c
    for c in df.columns:
        col_str = str(c).lower()
        if '户' in col_str or 'unit' in col_str:
            return c
    return None


def _find_room_column(df: pd.DataFrame) -> str | None:
    candidates = ['所属房间名称', '所属房间 [Room]', '所属房间', 'Room', '房间']
    for c in candidates:
        if c in df.columns:
            return c
    for c in df.columns:
        col_str = str(c)
        if '房间' in col_str or 'room' in col_str.lower():
            return c
    return None


def aggregate_bim_components(df_bim: pd.DataFrame) -> pd.DataFrame:
    building_col = _find_building_column(df_bim)
    level_col = _find_level_column(df_bim)
    unit_col = _find_unit_column(df_bim)
    room_col = _find_room_column(df_bim)
    if room_col is None:
        raise ValueError("BIM表中缺少房间/部位相关字段，无法分组聚合")

    group_candidates = []
    if building_col:
        group_candidates.append(building_col)
    if level_col:
        group_candidates.append(level_col)
    if unit_col:
        group_candidates.append(unit_col)
    group_candidates.extend([room_col, '族名称', '材料做法'])

    existing_keys = [k for k in group_candidates if k in df_bim.columns]

    quantity_keywords = ['面积', '个数', '数量', '体积', '长度']
    quantity_cols = [c for c in df_bim.columns if any(kw in str(c) for kw in quantity_keywords)]

    for col in quantity_cols:
        df_bim[col] = pd.to_numeric(df_bim[col], errors='coerce').fillna(0)

    agg_dict = {}
    for col in quantity_cols:
        agg_dict[col] = 'sum'

    for col in df_bim.columns:
        if col in existing_keys or col in quantity_cols:
            continue
        if col.startswith('['):
            continue
        agg_dict[col] = 'first'

    df_agg = df_bim.groupby(existing_keys, dropna=False, as_index=False).agg(agg_dict)

    total_qty = pd.Series(0.0, index=df_agg.index)
    for col in quantity_cols:
        if col in df_agg.columns:
            total_qty = total_qty + df_agg[col].fillna(0)
    df_agg['_工程量总计'] = total_qty

    return df_agg, quantity_cols


def determine_unit(df_agg: pd.DataFrame, quantity_cols: list) -> pd.Series:
    units = pd.Series('', index=df_agg.index)
    for col in quantity_cols:
        col_lower = str(col).lower()
        qty_values = pd.to_numeric(df_agg[col], errors='coerce').fillna(0)
        mask = qty_values > 0
        if '面积' in col_lower or 'area' in col_lower:
            units[mask] = 'm2'
        elif '个数' in col_lower or '数量' in col_lower or 'count' in col_lower or 'num' in col_lower:
            units[mask] = '个'
        elif '体积' in col_lower or 'volume' in col_lower:
            units[mask] = 'm3'
        elif '长度' in col_lower or 'length' in col_lower:
            units[mask] = 'm'
    units[units == ''] = '个'
    return units


def join_tables(df_agg: pd.DataFrame, df_material: pd.DataFrame,
                df_method: pd.DataFrame, df_rule: pd.DataFrame) -> pd.DataFrame:

    if '材料做法' not in df_agg.columns:
        raise ValueError("BIM聚合表中缺少 '材料做法' 字段")
    if '做法名称' not in df_method.columns:
        raise ValueError("材料做法表缺少 '做法名称' 字段")
    if '材料编号' not in df_method.columns:
        raise ValueError("材料做法表缺少 '材料编号' 字段")
    if not df_material.empty and '材料编号' not in df_material.columns:
        raise ValueError(f"材料表缺少 '材料编号' 字段。当前列名: {list(df_material.columns)}")

    df_joined = df_agg.merge(
        df_method,
        left_on='材料做法', right_on='做法名称',
        how='left', suffixes=('', '_method')
    )
    if not df_material.empty:
        df_joined = df_joined.merge(
            df_material, on='材料编号',
            how='left', suffixes=('', '_material')
        )
    if not df_rule.empty and '做法名称' in df_rule.columns:
        df_joined = df_joined.merge(
            df_rule, on='做法名称',
            how='left', suffixes=('', '_rule')
        )
    return df_joined


def generate_boq_dataframe(df_joined: pd.DataFrame, quantity_cols: list) -> pd.DataFrame:
    df_out = pd.DataFrame()

    building_col = _find_building_column(df_joined)
    level_col = _find_level_column(df_joined)
    unit_col = _find_unit_column(df_joined)
    room_col_name = _find_room_column(df_joined) or '所属房间名称'
    room_series = df_joined.get(room_col_name, pd.Series('', index=df_joined.index))

    name_map = [
        ('楼栋', building_col),
        ('标高', level_col),
        ('户号', unit_col),
    ]
    for out_name, src_name in name_map:
        if src_name and src_name in df_joined.columns:
            df_out[out_name] = df_joined[src_name]
        else:
            df_out[out_name] = ''

    practice = df_joined.get('材料做法', pd.Series('', index=df_joined.index)).fillna('').astype(str)
    room = room_series.fillna('').astype(str)
    has_practice = practice.str.strip() != ''
    has_room = room.str.strip() != ''
    both = has_practice & has_room
    df_out['清单名称'] = practice
    df_out.loc[both, '清单名称'] = practice[both] + '于' + room[both]
    df_out.loc[~has_practice & has_room, '清单名称'] = room[~has_practice & has_room]

    df_out['清单详细描述'] = df_joined.get('分层做法', pd.Series('', index=df_joined.index))
    df_out['供货方式'] = ''
    df_out['工程量'] = df_joined.get('_工程量总计', 0)
    df_out['单位'] = determine_unit(df_joined, quantity_cols)
    df_out['主材费'] = 0.0
    df_out['安装及其他费'] = 0.0
    df_out['综合单价'] = df_out['主材费'] + df_out['安装及其他费']
    df_out['价格'] = df_out['工程量'] * df_out['综合单价']

    rule_map = {
        '测算明细（工程）': '测算明细（工程）',
        '测算明细（材料）': '测算明细（材料）',
        '物资分类': '物资分类', '物资品牌': '物资品牌',
        '产品名称': '产品名称', '关键字': '关键字',
        '专业分类': '专业分类', '科目': '科目',
    }
    for target_col, source_col in rule_map.items():
        if source_col in df_joined.columns:
            df_out[target_col] = df_joined[source_col]
        else:
            df_out[target_col] = ''

    df_out['部位'] = room_series

    spec = df_joined.get('规格', pd.Series('', index=df_joined.index)).fillna('')
    mask_empty = spec == ''
    if '规格_material' in df_joined.columns:
        spec[mask_empty] = df_joined.loc[mask_empty, '规格_material'].fillna('')
    mask_empty = spec == ''
    spec[mask_empty] = df_joined.get('类型名称', pd.Series('', index=df_joined.index))[mask_empty].fillna('')
    mask_empty = spec == ''
    spec[mask_empty] = df_joined.get('族名称', pd.Series('', index=df_joined.index))[mask_empty].fillna('')
    df_out['规格尺寸'] = spec

    material_kind = df_joined.get('材料种类', pd.Series('', index=df_joined.index)).fillna('')
    mask_empty = material_kind == ''
    if '材料种类_material' in df_joined.columns:
        material_kind[mask_empty] = df_joined.loc[mask_empty, '材料种类_material'].fillna('')
    mask_empty = material_kind == ''
    material_kind[mask_empty] = df_joined.get('材质 [Material]', pd.Series('', index=df_joined.index)).fillna('')
    df_out['材料种类'] = material_kind

    df_out['做法'] = df_joined.get('材料做法', pd.Series('', index=df_joined.index))
    df_out['是否标准清单'] = '是'

    # Hidden trace keys for hierarchy browser component drill-down.
    df_out['__trace_room'] = room_series
    df_out['__trace_family'] = df_joined.get('族名称', pd.Series('', index=df_joined.index))
    df_out['__trace_practice'] = df_joined.get('材料做法', pd.Series('', index=df_joined.index))

    return df_out


def build_hierarchy_keys(df_boq: pd.DataFrame) -> tuple[list, list, list, list]:
    def get_vals(col):
        if col is None or col not in df_boq.columns:
            return ['全部']
        vals = df_boq[col].dropna().astype(str).str.strip()
        vals = vals[vals != '']
        if len(vals) == 0:
            return ['全部']
        unique = sorted(vals.unique().tolist())
        return ['全部'] + unique

    buildings = get_vals('楼栋')
    levels = get_vals('标高')
    units = get_vals('户号')
    rooms = get_vals(_find_room_column(df_boq) or '所属房间名称')
    return buildings, levels, units, rooms


def filter_by_hierarchy(df_boq: pd.DataFrame, sel_building, sel_level, sel_unit, sel_room) -> pd.DataFrame:
    mask = pd.Series(True, index=df_boq.index)

    def apply_filter(col, selected):
        if col not in df_boq.columns:
            return
        if selected is None or selected == [] or '全部' in selected:
            return
        mask[:] = mask & df_boq[col].astype(str).isin(selected)

    apply_filter('楼栋', sel_building)
    apply_filter('标高', sel_level)
    apply_filter('户号', sel_unit)
    room_col = _find_room_column(df_boq) or '所属房间名称'
    apply_filter(room_col, sel_room)
    return df_boq[mask]


def get_candidates_after_filter(df_boq: pd.DataFrame, sel_building, sel_level, sel_unit) -> tuple[list, list, list]:
    df_sub = filter_by_hierarchy(df_boq, sel_building, None, None, None)
    level_candidates = ['全部'] + sorted(df_sub['标高'].dropna().astype(str).str.strip().unique().tolist()) if '标高' in df_sub.columns else ['全部']

    df_sub = filter_by_hierarchy(df_boq, sel_building, sel_level, None, None)
    unit_candidates = ['全部'] + sorted(df_sub['户号'].dropna().astype(str).str.strip().unique().tolist()) if '户号' in df_sub.columns else ['全部']

    df_sub = filter_by_hierarchy(df_boq, sel_building, sel_level, sel_unit, None)
    room_col = _find_room_column(df_boq) or '所属房间名称'
    room_candidates = ['全部'] + sorted(df_sub[room_col].dropna().astype(str).str.strip().unique().tolist()) if room_col in df_sub.columns else ['全部']

    return level_candidates, unit_candidates, room_candidates


def get_components_for_row(df_bim: pd.DataFrame, boq_row: pd.Series, room_col_name: str) -> pd.DataFrame:
    building_col = _find_building_column(df_bim)
    level_col = _find_level_column(df_bim)
    unit_col = _find_unit_column(df_bim)
    bim_room_col = _find_room_column(df_bim)

    mask = pd.Series(True, index=df_bim.index)

    field_pairs = [
        (building_col, boq_row.get('楼栋', '')),
        (level_col, boq_row.get('标高', '')),
        (unit_col, boq_row.get('户号', '')),
        ('族名称', boq_row.get('__trace_family', '')),
        ('材料做法', boq_row.get('__trace_practice', '')),
        (bim_room_col or room_col_name, boq_row.get('__trace_room', '')),
    ]

    for src_col, target_value in field_pairs:
        if not src_col or src_col not in df_bim.columns:
            continue
        target_text = '' if pd.isna(target_value) else str(target_value).strip()
        if target_text == '':
            continue
        mask = mask & (df_bim[src_col].fillna('').astype(str).str.strip() == target_text)

    return df_bim[mask]
