"""Chinese labels for every official StarDeck profile (all 8 decks).

Reuses mk2_pages' existing names and fills the fields/actions that only the
other official profiles use. Every label for a used field/action contains CJK.
"""
import mk2_pages as M

EXTRA_FIELD_LABELS = {
    'ann_radr': ('雷达告警', '雷'), 'ann_shld': ('护盾告警', '盾'),
    'ann_thr': ('推进告警', '推'), 'ann_wpn': ('武器告警', '武'),
    'body_temp': ('体温', '温'), 'ext_temp': ('外部温度', '外'),
    'crew_role': ('乘员席', '席'), 'g_current': ('当前过载', '过'),
    'gravity': ('重力', '重'), 'hunger': ('饥饿', '饿'),
    'intoxication': ('醉酒', '醉'), 'pressure': ('气压', '压'),
    'thirst': ('口渴', '渴'), 'uec': ('信用点', '币'),
    'ifcs_g_safe_boost_off': ('加力解限', '安'),
    'ifcs_prox_assist_landing': ('近地辅助', '地'),
    'ifcs_spacebrake_boost': ('刹车加力', '刹'),
    'ifcs_speed_limiter': ('限速器', '限'),
    'ifcs_stability': ('稳定性', '稳'),
    'ifcs_wind_comp': ('风况补偿', '风'),
    'ifcs_command_behaviour': ('操控行为', '控'),
    'ifcs_core': ('飞控核心', '核'), 'ifcs_cruise': ('巡航控制', '巡'),
    'ifcs_esp': ('精准操控', '增'), 'ifcs_g_safe': ('过载保护', 'G安'),
    'ifcs_gravity_comp': ('重力补偿', '补'),
    'ifcs_prox_assist': ('近距辅助', '近'),
    'light_amp': ('增光夜视', '光'), 'pwr_all': ('总电源', '总'),
    'transformation': ('形态切换', '形'), 'vtol': ('垂直起降', '垂'),
    'wpn_gimbal': ('武器云台', '台'), 'wpn_lag_pip': ('滞后准星', '迟'),
    'wpn_magnified': ('倍镜', '镜'), 'wpn_pip_fade': ('准星淡出', '淡'),
    'wpn_prec_lines': ('精准线', '线'), 'wpn_single_pip': ('单准星', '单'),
    'wpn_stagger': ('交错开火', '散'),
}

EXTRA_ACTION_LABELS = {
    'flight-instrument': ('飞行仪表', '仪'),
    'foip_cyclechannel': ('切换频道', '频'),
    'foip_pushtotalk': ('按住说话', '说'),
    'foip_pushtotalk_proximity': ('本地通话', '本'),
    'foip_viewownplayer': ('查看自己', '己'),
    'headtrack_enabled': ('头部追踪', '追'),
    'headtrack_recenter_device': ('头追回中', '追'),
    'hmd_recenter': ('重置头显', '显'),
    'hmd_theater_mode_toggle': ('影院模式', '院'),
    'hmd_toggle': ('头显开关', '显'),
    'pc_pit_inventory': ('物品栏', '栏'),
    'toggleEquipHelmet': ('穿脱头盔', '盔'),
    'tractor_beam_vehicle_decrease_distance': ('牵引拉近', '牵'),
    'tractor_beam_vehicle_increase_distance': ('牵引推远', '牵'),
    'v_atc_loading_area_request': ('请求装卸区', '卸'),
    'v_enter_remote_turret_1': ('遥控炮塔1', '塔'),
    'v_enter_remote_turret_2': ('遥控炮塔2', '塔'),
    'v_enter_remote_turret_3': ('遥控炮塔3', '塔'),
    'v_flight_advanced_hud_toggle': ('高级HUD', 'H'),
    'v_flightready': ('飞行就绪', '飞'),
    'v_ifcs_speed_limiter_down': ('限速减', '减'),
    'v_ifcs_speed_limiter_up': ('限速加', '加'),
    'v_salvage_focus_disintegrate': ('分解聚焦', '解'),
    'v_salvage_focus_fracture': ('断裂聚焦', '裂'),
    'v_set_refuel_mode': ('加油模式', '油'),
    'v_target_hail': ('目标呼叫', '呼'),
    'v_toggle_all_portlocks': ('舱门锁', '港'),
    'v_toggle_docking_request': ('请求对接', '对'),
    'v_toggle_mining_laser_type': ('采矿激光切换', '激'),
    'visor_wipe': ('擦拭面罩', '擦'),
}

EXTRA_PAGE_CN = {
    'Ship Weapons': '舰船武器', 'Ship IFCS': '舰船飞控',
    'Signal': '信号', 'Hostile': '敌对', 'Mood': '心情', 'Happy': '开心',
    'Common': '常用',
}
EXTRA_LABEL_CN = {'PILOT': '飞行', 'COMMS': '通讯'}

SPECIAL_CN = dict(M.SPECIAL_LABELS)
SPECIAL_CN.update({
    'flight-instrument': ('飞行仪表', '仪'), 'mission': ('任务', '务'),
    'pilot': ('飞行员', '员'),
})


def page_cn(name):
    return M.PAGE_CN.get(name) or EXTRA_PAGE_CN.get(name) or str(name)


def field_label(field):
    for table in (M.GAUGE_LABELS, M.ANN_LABELS, M.TOGGLE_LABELS, EXTRA_FIELD_LABELS):
        if field in table:
            return table[field]
    return ('数值', '值')


def action_label(action):
    for table in (M.ACTION_LABELS, EXTRA_ACTION_LABELS, SPECIAL_CN):
        if action in table:
            return table[action]
    return ('动作', '动')


def folder_label(target):
    return EXTRA_PAGE_CN.get(target, str(target or '分组'))


def override_label(label, fallback):
    if not label:
        return fallback
    label = str(label)
    return EXTRA_LABEL_CN.get(label, label)
