"""Typed StarDeck display data for the multi-device bridge. Never talks to a device."""
import math
import mk2_pages as M
import deck_i18n as I

# Pinned subset of reference/.../crates/sc-field-catalog/fields.toml.
FIELDS={'ann_radr': ('vehicle.state.annunciators.radr', ()),
 'ann_shld': ('vehicle.state.annunciators.shld', ()),
 'ann_thr': ('vehicle.state.annunciators.thr', ()),
 'ann_wpn': ('vehicle.state.annunciators.wpn', ()),
 'body_temp': ('actor.vitals.body_temperature', ()),
 'crew_role': ('actor.state.crew_role', ()),
 'ext_temp': ('actor.environment.external_temperature', ()),
 'g_current': ('vehicle.state.flight.instruments.g_meter.current', ()),
 'gravity': ('actor.vitals.gravity', ()),
 'hunger': ('actor.vitals.hunger', ()),
 'ifcs_command_behaviour': ('vehicle.state.flight.settings.ifcs_command_behaviour', ('v_ifcs_command_toggle',)),
 'ifcs_core': ('vehicle.state.flight.settings.ifcs_core', ('v_ifcs_core_toggle',)),
 'ifcs_cruise': ('vehicle.state.flight.settings.ifcs_cruise_mode', ('v_ifcs_throttle_swap_mode',)),
 'ifcs_esp': ('vehicle.state.flight.settings.ifcs_esp', ('v_ifcs_toggle_esp',)),
 'ifcs_g_safe': ('vehicle.state.flight.settings.ifcs_g_safe', ('v_ifcs_toggle_gforce_safety',)),
 'ifcs_g_safe_boost_off': ('vehicle.state.flight.settings.ifcs_g_safe_disabled_by_boost', ()),
 'ifcs_gravity_comp': ('vehicle.state.flight.settings.ifcs_gravity_compensation',
                       ('v_ifcs_gravity_compensation_toggle',)),
 'ifcs_prox_assist': ('vehicle.state.flight.settings.ifcs_proximity_assist', ('v_ifcs_proximity_assist_toggle',)),
 'ifcs_prox_assist_landing': ('vehicle.state.flight.settings.ifcs_proximity_assist_landing', ()),
 'ifcs_spacebrake_boost': ('vehicle.state.flight.settings.ifcs_spacebreak_enables_boost', ()),
 'ifcs_speed_limiter': ('vehicle.state.flight.settings.ifcs_speed_limiter', ('v_ifcs_speed_limiter_toggle',)),
 'ifcs_stability': ('vehicle.state.flight.settings.ifcs_stability', ('v_ifcs_stability_toggle',)),
 'ifcs_wind_comp': ('vehicle.state.flight.settings.ifcs_wind_compensation', ('v_ifcs_wind_compensation_toggle',)),
 'intoxication': ('actor.vitals.intoxication_level', ()),
 'light_amp': (None, ('v_light_amplification_toggle',)),
 'pressure': ('actor.vitals.pressure', ()),
 'pwr_all': ('vehicle.state.power', ('v_power_toggle',)),
 'thirst': ('actor.vitals.thirst', ()),
 'transformation': ('vehicle.state.flight.state.transformation', ('v_transform_deploy', 'v_transform_retract')),
 'uec': ('actor.state.uec_balance', ()),
 'vtol': ('vehicle.state.flight.state.vtol', ('v_vtol_toggle',)),
 'wpn_gimbal': ('weapons.settings.gimbals_locked', ('v_weapon_gimbals_state_toggle',)),
 'wpn_lag_pip': ('weapons.settings.use_lag_pips', ('v_weapon_pip_toggle_lead_lag',)),
 'wpn_magnified': ('weapons.settings.magnified_ui', ('v_weapon_ui_scale_toggle',)),
 'wpn_pip_fade': ('weapons.settings.use_fading_pips', ('v_weapon_pip_fade_toggle',)),
 'wpn_prec_lines': ('weapons.settings.precision_lines', ('v_weapon_pip_prec_line_toggle',)),
 'wpn_single_pip': ('weapons.settings.use_single_pips', ('v_weapon_pip_combination_type_toggle',)),
 'wpn_stagger': ('weapons.settings.staggered_fire', ('v_weapon_staggered_fire_toggle',))}
def read(frame,path):
    obj=frame
    for k in path.split('.'):
        if obj is None:return None
        desc=obj.DESCRIPTOR.fields_by_name.get(k)
        if not desc or (desc.has_presence and not obj.HasField(k)):return None
        obj=getattr(obj,k)
    if isinstance(obj,float) and not math.isfinite(obj):return None
    return obj

def extra_value(field,frame):
    if field=='light_amp':
        t=read(frame,'turret.light_amplification')
        return read(frame,'vehicle.state.flight.settings.flight_light_amplification') if t is None else t
    if field=='density':return read(frame,'vehicle.state.flight.instruments.atmospheric_density')
    if field not in FIELDS:return None
    x=read(frame,FIELDS[field][0])
    if field=='pwr_all':return M.ship_power(x)
    if x is None:return None
    if hasattr(x,'active'):return x.active
    return not x if field=='wpn_gimbal' else x

def extra_actions(field):
    return FIELDS.get(field,(None,()))[1]

def action_for(cell,frame,actions):
    field=cell.get('field')
    choices=extra_actions(field)
    if not choices or M.cell_kind(cell)!='state-toggle':
        return M.cell_action(cell,frame,actions)
    path=FIELDS[field][0]
    if path and getattr(read(frame,path),'enabled',True) is False:
        return None,False,'unavailable'
    v=extra_value(field,frame)
    if v is None:return None,False,'no_data'
    if field in ('transformation','vtol') and v not in (1,3):return None,False,'transient'
    act=choices[-1] if field=='transformation' and v==3 else choices[0]
    return act,act in actions,'toggle' if act in actions else 'unsupported'

def reading(cell,status,frame,fresh,actions):
    kind=M.cell_kind(cell)
    field=cell.get('field')
    if kind=='special':
        name=cell['action']
        label,badge=I.action_label(name)
        if name=='flight-instrument':
            field=cell.get('settings',{}).get('fi_metric')
            label,badge=('速度','速') if field=='speed' else ('大气密度','气')
            kind='gauge'
            cell={'kind':'gauge','field':field}
    else:
        label,badge=I.field_label(field)
    label=I.override_label(cell.get('label'),label)
    def make(value,sub='',color=M.DIM,level=None):
        return M.make_visual({'special':'gauge','state-toggle':'toggle'}.get(kind,kind),label,value,sub,color,level=level,badge=badge,icon=M.cell_old_icon(cell))
    if status!='CONNECTED':return make(M.WAIT_VALUE.get(status,'未连接'))
    if not fresh or frame is None:return make('数据过期','',M.GOLD)
    if kind in ('special','annunciator') or field in M.GAUGE_LABELS or field in M.TOGGLE_LABELS:
        v=M.build_cell_visual(cell,frame,actions)
        v.update(label=label,badge=badge,icon=M.cell_old_icon(cell))
        return v
    x=extra_value(field,frame)
    if field=='pwr_all':
        if x is None:return make('—')
        color={'已启动':M.MINT,'待机':M.GOLD,'已关':M.DIM}[x]
        return make(x,'短按' if action_for(cell,frame,actions)[1] else '只读',color)
    if x is None:return make('无数据')
    if field in ('vtol','transformation'):
        if x not in (1,2,3,4):return make('无数据')
        enabled=action_for(cell,frame,actions)[1]
        return make(M.GEAR_CN[x],'切换中' if x in (2,4) else ('短按' if enabled else '只读'),M.MINT if x==3 else M.GOLD if x in (2,4) else M.DIM)
    if isinstance(x,bool):return make('已开' if x else '已关','短按' if action_for(cell,frame,actions)[1] else '只读',M.MINT if x else M.DIM)
    if field in ('hunger','thirst'):
        pct=M._gauge_pct(x)
        return make('无数据') if pct is None else make(f'{pct:.0f}%','',M.reserve_color(pct),pct)
    if field=='crew_role':return make({1:'飞行员',2:'炮手',3:'船员'}.get(x,'无数据'),'',M.CYAN)
    if field=='body_temp':
        x=x.current
        if not math.isfinite(x):return make('无数据')
    if field=='uec':return make(str(x) if abs(x)<10000 else f'{x/1e4:.1f}万','信用点',M.CYAN)
    unit={'body_temp':'°','ext_temp':'℃','pressure':'百帕','gravity':'倍重力','g_current':'倍重力','intoxication':'级'}.get(field,'')
    return make(f'{x:.1f}' if isinstance(x,float) else str(x),unit,M.CYAN)

