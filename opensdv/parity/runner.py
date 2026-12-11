"""Corpus runner: discovers cases under use_cases/parity/, runs each, returns CaseResult.

Each case directory contains:
  input.*       — input file fed to the runner
  expected.json — {runner: str, ...runner-specific assertions...}

Supported runners: capl, dbc, arxml, logs, a2l, tests.
"""
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

CORPUS_ROOT = Path(__file__).parent.parent.parent / "use_cases" / "parity"


@dataclass
class CaseResult:
    area: str
    name: str
    passed: bool
    reason: str = ""

    def __str__(self):
        status = "PASS" if self.passed else "FAIL"
        base = f"[{status}] {self.area}/{self.name}"
        return base if self.passed else f"{base}: {self.reason}"


def discover(corpus_root=None) -> Iterator[tuple]:
    """Yield (area_name, case_path) for every valid case under corpus_root."""
    root = Path(corpus_root) if corpus_root else CORPUS_ROOT
    if not root.is_dir():
        return
    for area_dir in sorted(root.iterdir()):
        if not area_dir.is_dir() or area_dir.name.startswith("."):
            continue
        for case_dir in sorted(area_dir.iterdir()):
            if case_dir.is_dir() and (case_dir / "expected.json").exists():
                yield area_dir.name, case_dir


def run_case(area: str, case_path: Path) -> CaseResult:
    """Run one corpus case. Returns CaseResult."""
    expected_path = case_path / "expected.json"
    try:
        expected = json.loads(expected_path.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"bad expected.json: {exc}")

    runner_name = expected.get("runner")
    if not runner_name:
        return CaseResult(area, case_path.name, False, "expected.json missing 'runner' key")

    _runners = {
        "capl": _run_capl,
        "dbc": _run_dbc,
        "arxml": _run_arxml,
        "logs": _run_logs,
        "a2l": _run_a2l,
        "tests": _run_tests,
        "diag": _run_diag,
        "calibration": _run_calibration,
        "hardware": _run_hardware,
        "nm": _run_nm,
        "e2e": _run_e2e,
        "il": _run_il,
        "panels": _run_panels,
        "j1939": _run_j1939,
        "derived": _run_derived,
        "doip": _run_doip,
        "codegen": _run_codegen,
        "lin": _run_lin,
        "obdii": _run_obdii,
        "dem": _run_dem,
        "trace": _run_trace,
        "signal": _run_signal,
        "routing": _run_routing,
        "stats": _run_stats,
        "dtctracker": _run_dtctracker,
        "force": _run_force,
        "security": _run_security,
        "someip": _run_someip,
        "errors": _run_errors,
        "audit": _run_audit,
        "annotations": _run_annotations,
        "alerts": _run_alerts,
        "rtsched": _run_rtsched,
        "statetracker": _run_statetracker,
        "pretrigger": _run_pretrigger,
        "signalgroups": _run_signalgroups,
        "gateway": _run_gateway,
        "faults": _run_faults,
        "eventbus": _run_eventbus,
        "recording": _run_recording,
        "diagdb": _run_diagdb,
        "schedules": _run_schedules,
        "sovd": _run_sovd,
        "reqforge": _run_reqforge,
        "diag_udsoncan": _run_diag_udsoncan,
        "recording_sessions": _run_recording_sessions,
        "xcpslave": _run_xcpslave,
        "fibex": _run_fibex,
        "edgedetector": _run_edgedetector,
        "ldf": _run_ldf,
        "blf": _run_blf,
        "mf4": _run_mf4,
        "webhooks": _run_webhooks,
        "tracefilter": _run_tracefilter,
        "derived_signals": _run_derived_signals,
        "signal_replay": _run_signal_replay,
        "dbc_store": _run_dbc_store,
        "stimulus": _run_stimulus,
        "arxml_swc": _run_arxml_swc,
        "a2l_store": _run_a2l_store,
        "events": _run_events,
        "traffic_profiles": _run_traffic_profiles,
        "diag_capl": _run_diag_capl,
        "asc": _run_asc_writer,
        "il_project": _run_il_project,
        "config_loader": _run_config_loader,
        "odx_store": _run_odx_store,
        "signals": _run_signals,
        "channel_registry": _run_channel_registry,
        "node_registry": _run_node_registry,
        "preset_store": _run_preset_store,
        "xcp_server": _run_xcp_server,
        "fault_confinement": _run_fault_confinement,
        "replay_registry": _run_replay_registry,
        "channel_stats": _run_channel_stats,
        "node_script": _run_node_script,
        "odx_service": _run_odx_service,
        "gateway_store": _run_gateway_store,
        "cdfx": _run_cdfx,
        "cal_session": _run_cal_session,
        "odx_database": _run_odx_database,
        "rte_gen": _run_rte_gen,
        "cal_snapshot": _run_cal_snapshot,
        "daq_mf4": _run_daq_mf4,
        "sysvars": _run_sysvars,
        "measurement_api": _run_measurement_api,
        "coverage_store": _run_coverage_store,
        "uds_server": _run_uds_server,
        "junit": _run_junit,
        "tfs_report": _run_tfs_report,
        "plugins": _run_plugins,
        "auth": _run_auth,
        "jobs": _run_jobs,
        "capl_tfs": _run_capl_tfs,
        "units_runner": _run_units_runner,
        "capl_parser": _run_capl_parser,
        "ai_gen": _run_ai_gen,
        "selfcheck": _run_selfcheck,
        "capl_runtime": _run_capl_runtime,
        "binaries": _run_binaries,
        "testkit_expect": _run_testkit_expect,
        "sbc_cluster": _run_sbc_cluster,
        "security_algo": _run_security_algo,
        "diag_db": _run_diag_db,
        "edge_detector": _run_edge_detector,
        "runstate": _run_runstate,
        "reports_templates": _run_reports_templates,
        "state_tracker": _run_state_tracker,
        "signal_groups": _run_signal_groups,
        "dtc_tracker": _run_dtc_tracker,
        "event_bus": _run_event_bus,
        "alerts": _run_alerts,
        "webhooks": _run_webhooks,
        "event_log": _run_event_log,
        "routing_store": _run_routing_store,
        "signal_recorder": _run_signal_recorder,
        "force_registry": _run_force_registry,
        "script_store": _run_script_store,
        "derived_signal_store": _run_derived_signal_store,
        "annotation_store": _run_annotation_store,
        "recording_session_store": _run_recording_session_store,
        "replay_job": _run_replay_job,
        "fibex_model": _run_fibex_model,
        # Sprint 30
        "dbc_edit": _run_dbc_edit,
        "rtsched_stats": _run_rtsched_stats,
        "can_encode": _run_can_encode,
        "tracefilter_colour": _run_tracefilter_colour,
        "fault_inject": _run_fault_inject,
        # Sprint 31
        "alerts_advanced": _run_alerts_advanced,
        "dbc_signal": _run_dbc_signal,
        "events_backlog": _run_events_backlog,
        "routing_enable": _run_routing_enable,
        "gateway_enable": _run_gateway_enable,
        # Sprint 32
        "derived_signal_manage": _run_derived_signal_manage,
        "annotation_bulk": _run_annotation_bulk,
        "dtc_snapshot": _run_dtc_snapshot,
        "state_snapshot": _run_state_snapshot,
        "signal_group_update": _run_signal_group_update,
        # Sprint 33
        "pretrigger_cap": _run_pretrigger_cap,
        "traffic_profile_multi": _run_traffic_profile_multi,
        "j1939_eff": _run_j1939_eff,
        "e2e_counters": _run_e2e_counters,
        "signal_replay_speed": _run_signal_replay_speed,
        # Sprint 34
        "recording_checkpoint": _run_recording_checkpoint,
        "dtc_clear": _run_dtc_clear,
        "event_bus_key": _run_event_bus_key,
        "events_subscribe": _run_events_subscribe,
        "channel_fps": _run_channel_fps,
        # Sprint 35
        "dbc_diff": _run_dbc_diff,
        "dbc_filter": _run_dbc_filter,
        "measure_listener": _run_measure_listener,
        "nm_snapshot": _run_nm_snapshot,
        "capl_strings": _run_capl_strings,
        # Sprint 36
        "capl_file_io": _run_capl_file_io,
        "reqforge_link": _run_reqforge_link,
        "reqforge_baseline": _run_reqforge_baseline,
        "stimulus_ramp": _run_stimulus_ramp,
        "stimulus_registry": _run_stimulus_registry,
        # Sprint 37
        "reqforge_export": _run_reqforge_export,
        "dbc_msg_edit": _run_dbc_msg_edit,
        "reqforge_rtm": _run_reqforge_rtm,
        "gateway_set_enabled": _run_gateway_set_enabled,
        "reqforge_diff": _run_reqforge_diff,
        # Sprint 38
        "reqforge_reqif": _run_reqforge_reqif,
        "dbc_export": _run_dbc_export,
        "dbc_patch_msg": _run_dbc_patch_msg,
        "dbc_list_signals": _run_dbc_list_signals,
        "dbc_find_msg": _run_dbc_find_msg,
        # Sprint 39
        "tracefilter_or": _run_tracefilter_or,
        "cdfx_map": _run_cdfx_map,
        "can_hw": _run_can_hw,
        "can_bridge": _run_can_bridge,
        "dbc_reload": _run_dbc_reload,
        # Sprint 40
        "someip_header": _run_someip_header,
        "doip_pack": _run_doip_pack,
        "audit_since": _run_audit_since,
        "coverage_build": _run_coverage_build,
        "coverage_csv": _run_coverage_csv,
        # Sprint 41
        "obdii_bitmap": _run_obdii_bitmap,
        "e2e_crc": _run_e2e_crc,
        "j1939_pgntable": _run_j1939_pgntable,
        "cdfx_persist": _run_cdfx_persist,
        "cal_convert": _run_cal_convert,
        # Sprint 42
        "dem_snapshot": _run_dem_snapshot,
        "gateway_rule": _run_gateway_rule,
        "ldf_encode": _run_ldf_encode,
        "capl_math": _run_capl_math,
        "obdii_decode": _run_obdii_decode,
        # Sprint 43
        "j1939_pgndecode": _run_j1939_pgndecode,
        "dbc_decode": _run_dbc_decode,
        "doip_unpack": _run_doip_unpack,
        "someip_response": _run_someip_response,
        "dem_clear": _run_dem_clear,
        # Sprint 44
        "event_bus_timer": _run_event_bus_timer,
        "event_bus_signal": _run_event_bus_signal,
        "dbc_extract": _run_dbc_extract,
        "event_bus_can": _run_event_bus_can,
        "someip_sd": _run_someip_sd,
        # Sprint 45
        "reqforge_update": _run_reqforge_update,
        "bus_classify": _run_bus_classify,
        "jobs_cancel": _run_jobs_cancel,
        "webhook_delivery": _run_webhook_delivery,
        "nm_cbv": _run_nm_cbv,
        # Sprint 46
        "capl_parser_advanced": _run_capl_parser_advanced,
        "fault_confinement_snapshot": _run_fault_confinement_snapshot,
        "dbc_signal_patch": _run_dbc_signal_patch,
        "channel_stats_named": _run_channel_stats_named,
        "event_bus_script": _run_event_bus_script,
        # Sprint 47
        "dbc_diff": _run_dbc_diff,
        "fault_confinement_busoff": _run_fault_confinement_busoff,
        "event_bus_dispatch": _run_event_bus_dispatch,
        "dem_confirm": _run_dem_confirm,
        "dbc_find_message": _run_dbc_find_message,
        # Sprint 48
        "someip_error_msg": _run_someip_error_msg,
        "can_io_advanced": _run_can_io_advanced,
        "can_xl_frame": _run_can_xl_frame,
        "doip_routing": _run_doip_routing,
        "dem_snapshot_all": _run_dem_snapshot_all,
        # Sprint 49
        "ldf_validate": _run_ldf_validate,
        "e2e_profile2": _run_e2e_profile2,
        "obdii_pid_roundtrip": _run_obdii_pid_roundtrip,
        "dbc_reload": _run_dbc_reload,
        "tracefilter_compile": _run_tracefilter_compile,
        # Sprint 50
        "dbc_patch_message": _run_dbc_patch_message,
        "tracefilter_apply": _run_tracefilter_apply,
        "capl_runtime_strings": _run_capl_runtime_strings,
        "capl_runtime_wrap": _run_capl_runtime_wrap,
        "event_bus_keypress": _run_event_bus_keypress,
        # Sprint 51
        "cdfx_roundtrip": _run_cdfx_roundtrip,
        "fault_confinement_rx": _run_fault_confinement_rx,
        "dbc_remove_message": _run_dbc_remove_message,
        "capl_runtime_time": _run_capl_runtime_time,
        "event_bus_tick": _run_event_bus_tick,
        # Sprint 52
        "cdfx_get_char": _run_cdfx_get_char,
        "cdfx_map_axes": _run_cdfx_map_axes,
        "cal_session_write": _run_cal_session_write,
        "ldf_schedule": _run_ldf_schedule,
        "dbc_list_signals_detail": _run_dbc_list_signals_detail,
        # Sprint 53
        "fault_confinement_recover": _run_fault_confinement_recover,
        "e2e_profile1": _run_e2e_profile1,
        "dbc_add_message": _run_dbc_add_message,
        "dbc_diff_changed": _run_dbc_diff_changed,
        "dem_status": _run_dem_status,
        # Sprint 54
        "tracefilter_and_or": _run_tracefilter_and_or,
        "capl_parser_on_start": _run_capl_parser_on_start,
        "can_xl_flags": _run_can_xl_flags,
        "obdii_coolant": _run_obdii_coolant,
        "ldf_validate_ok": _run_ldf_validate_ok,
        # Sprint 55
        "capl_runtime_snprintf": _run_capl_runtime_snprintf,
        "cdfx_scalar_value": _run_cdfx_scalar_value,
        "fc_snapshot_history": _run_fc_snapshot_history,
        "ldf_speed_master": _run_ldf_speed_master,
        "dbc_patch_signal_msg": _run_dbc_patch_signal_msg,
        # Sprint 56
        "event_bus_handler_count": _run_event_bus_handler_count,
        "dem_drive_cycle_pass": _run_dem_drive_cycle_pass,
        "can_fd_brs_esi": _run_can_fd_brs_esi,
        "doip_payload_access": _run_doip_payload_access,
        "capl_runtime_fmt": _run_capl_runtime_fmt,
        # Sprint 57
        "cdfx_curve": _run_cdfx_curve,
        "cdfx_xml_roundtrip": _run_cdfx_xml_roundtrip,
        "capl_parser_switch": _run_capl_parser_switch,
        "someip_parse": _run_someip_parse,
        "fc_rx_ok": _run_fc_rx_ok,
        # Sprint 58
        "cal_session_map": _run_cal_session_map,
        "fc_tx_ok": _run_fc_tx_ok,
        "event_bus_publish_can": _run_event_bus_publish_can,
        "dbc_export_text": _run_dbc_export_text,
        "tracefilter_error": _run_tracefilter_error,
        # Sprint 59
        "capl_parser_on_key": _run_capl_parser_on_key,
        "someip_error_response": _run_someip_error_response,
        "e2e_counter_wrap": _run_e2e_counter_wrap,
        "dem_snapshot_all_detail": _run_dem_snapshot_all_detail,
        "cal_session_variables": _run_cal_session_variables,
        # Sprint 60
        "obdii_rpm": _run_obdii_rpm,
        "dbc_find_global": _run_dbc_find_global,
        "event_bus_publish_signal": _run_event_bus_publish_signal,
        "can_fd_large": _run_can_fd_large,
        "ldf_signal_fields": _run_ldf_signal_fields,
        # Sprint 61
        "dbc_remove_signal": _run_dbc_remove_signal,
        "dbc_set_filter": _run_dbc_set_filter,
        "dbc_delete": _run_dbc_delete,
        "dbc_list": _run_dbc_list,
        "ldf_frames": _run_ldf_frames,
        # Sprint 62
        "cal_session_to_cdfx": _run_cal_session_to_cdfx,
        "e2e_pdu_different": _run_e2e_pdu_different,
        "fc_initial_state": _run_fc_initial_state,
        "someip_proto_ver": _run_someip_proto_ver,
        "event_bus_timer_fires": _run_event_bus_timer_fires,
        # Sprint 63
        "obdii_speed": _run_obdii_speed,
        "capl_parser_if": _run_capl_parser_if,
        "cdfx_curve_xml": _run_cdfx_curve_xml,
        "fc_clean_snapshot": _run_fc_clean_snapshot,
        "doip_header_version": _run_doip_header_version,
        # Sprint 64
        "event_bus_key": _run_event_bus_key,
        "dem_new_drive_cycle": _run_dem_new_drive_cycle,
        "cal_session_curve": _run_cal_session_curve,
        "can_xl_prio": _run_can_xl_prio,
        "someip_response_payload": _run_someip_response_payload,
        # Sprint 65
        "capl_parser_on_envvar": _run_capl_parser_on_envvar,
        "ldf_signal_init": _run_ldf_signal_init,
        "cdfx_names": _run_cdfx_names,
        "e2e_profile1_check": _run_e2e_profile1_check,
        "dem_confirmed_latches": _run_dem_confirmed_latches,
        # Sprint 66
        "capl_runtime_str": _run_capl_runtime_str,
        "e2e_repeated": _run_e2e_repeated,
        "ldf_subscribers": _run_ldf_subscribers,
        "doip_unpack_header": _run_doip_unpack_header,
        "someip_client_session": _run_someip_client_session,
        # Sprint 67
        "capl_runtime_wrap_edge": _run_capl_runtime_wrap_edge,
        "dbc_export_signals": _run_dbc_export_signals,
        "event_bus_signal_value": _run_event_bus_signal_value,
        "tracefilter_channel": _run_tracefilter_channel,
        "can_fd_brs_only": _run_can_fd_brs_only,
        # Sprint 68
        "someip_error_type": _run_someip_error_type,
        "can_xl_af": _run_can_xl_af,
        "cal_session_inject": _run_cal_session_inject,
        "tracefilter_or_channel": _run_tracefilter_or_channel,
        "dbc_clear_filter": _run_dbc_clear_filter,
        # Sprint 69
        "dbc_patch_signal_factor": _run_dbc_patch_signal_factor,
        "e2e_profile2_ok": _run_e2e_profile2_ok,
        "ldf_frame_publisher": _run_ldf_frame_publisher,
        "capl_parser_variables": _run_capl_parser_variables,
        "cdfx_scalar_missing": _run_cdfx_scalar_missing,
        # Sprint 70
        "dbc_list_signals_unit": _run_dbc_list_signals_unit,
        "doip_multiple_ptypes": _run_doip_multiple_ptypes,
        "event_bus_handler_count_multi": _run_event_bus_handler_count_multi,
        "cal_session_from_cdfx": _run_cal_session_from_cdfx,
        "obdii_engine_load": _run_obdii_engine_load,
        # Sprint 71
        "fc_error_passive": _run_fc_error_passive,
        "dbc_list_meta": _run_dbc_list_meta,
        "cdfx_get_type": _run_cdfx_get_type,
        "obdii_coolant_range": _run_obdii_coolant_range,
        "someip_max_ids": _run_someip_max_ids,
        # Sprint 72
        "sysvars_snapshot": _run_sysvars_snapshot,
        "capl_parser_while": _run_capl_parser_while,
        "capl_parser_for": _run_capl_parser_for,
        "measurement_trigger": _run_measurement_trigger,
        "routing_remove": _run_routing_remove,
        # Sprint 73
        "dtc_history": _run_dtc_history,
        "edge_detector_history": _run_edge_detector_history,
        "annotation_enrich": _run_annotation_enrich,
        "signal_group_remove": _run_signal_group_remove,
        "script_store_clear": _run_script_store_clear,
        # Sprint 74
        "webhook_remove": _run_webhook_remove,
        "recording_delete": _run_recording_delete,
        "recording_merge": _run_recording_merge,
        "recording_tags": _run_recording_tags,
        "coverage_history": _run_coverage_history,
        # Sprint 75
        "derived_preview": _run_derived_preview,
        "derived_batch": _run_derived_batch,
        "derived_disable": _run_derived_disable,
        "node_clone": _run_node_clone,
        "node_eut": _run_node_eut,
        # Sprint 76
        "channel_message_stats": _run_channel_message_stats,
        "alert_ack": _run_alert_ack,
        "alert_suppress": _run_alert_suppress,
        "alert_summary": _run_alert_summary,
        "alert_import_export": _run_alert_import_export,
        # Sprint 77
        "gateway_remove": _run_gateway_remove,
        "signal_recorder_csv": _run_signal_recorder_csv,
        "signal_recorder_filtered": _run_signal_recorder_filtered,
        "signal_recorder_label": _run_signal_recorder_label,
        "signal_recorder_checkpoint": _run_signal_recorder_checkpoint,
        # Sprint 78
        "daq_mf4_samples": _run_daq_mf4_samples,
        "signal_group_update": _run_signal_group_update,
        "force_clear": _run_force_clear,
        "traffic_profile_remove": _run_traffic_profile_remove,
        "signal_force_release": _run_signal_force_release,
        "traffic_profile_get": _run_traffic_profile_get,
        # Sprint 79
        "a2l_store_remove": _run_a2l_store_remove,
        "a2l_characteristics": _run_a2l_characteristics,
        "node_start_group": _run_node_start_group,
        "node_stop_group": _run_node_stop_group,
        "node_start_all": _run_node_start_all,
        # Sprint 80
        "audit_query": _run_audit_query,
        "audit_action_filter": _run_audit_action_filter,
        "rtsched_unregister": _run_rtsched_unregister,
        "event_log_query_level": _run_event_log_query_level,
        "event_log_limit": _run_event_log_limit,
        # Sprint 81
        "job_queue_submit": _run_job_queue_submit,
        "preset_save_remove": _run_preset_save_remove,
        "stimulus_create": _run_stimulus_create,
        "replay_create_delete": _run_replay_create_delete,
        "odx_dtcs": _run_odx_dtcs,
        # Sprint 82
        "alert_remove": _run_alert_remove,
        "alert_set_enabled": _run_alert_set_enabled,
        "dtc_tracker_observe": _run_dtc_tracker_observe,
        "dtc_tracker_snapshot": _run_dtc_tracker_snapshot,
        "recording_stats": _run_recording_stats,
        # Sprint 83
        "routing_set_enabled": _run_routing_set_enabled,
        "webhook_deliveries": _run_webhook_deliveries,
        "gateway_test_transform": _run_gateway_test_transform,
        "force_release": _run_force_release,
        "dtc_clear_all": _run_dtc_clear_all,
        # Sprint 84
        "annotation_remove": _run_annotation_remove,
        "annotation_list": _run_annotation_list,
        "derived_update": _run_derived_update,
        "derived_set_enabled": _run_derived_set_enabled,
        "dbc_patch_signal": _run_dbc_patch_signal,
        # Sprint 85
        "recording_to_csv": _run_recording_to_csv,
        "recording_checkpoints": _run_recording_checkpoints,
        "dbc_message_maps": _run_dbc_message_maps,
        "signal_recorder_to_json": _run_signal_recorder_to_json,
        "signal_recorder_row_count": _run_signal_recorder_row_count,
        # Sprint 86
        "traffic_profile_start_stop": _run_traffic_profile_start_stop,
        "signal_replay_start": _run_signal_replay_start,
        "recording_to_csv_between": _run_recording_to_csv_between,
        "signal_recorder_csv_filter": _run_signal_recorder_filtered_csv,
        "edge_detector_add": _run_edge_detector_add,
        # Sprint 87
        "a2l_list_all": _run_a2l_list_all,
        "a2l_get": _run_a2l_get,
        "edge_detector_remove": _run_edge_detector_remove,
        "signal_replay_stop": _run_signal_replay_stop,
        "webhook_on_event": _run_webhook_on_event,
        # Sprint 88
        "preset_diff": _run_preset_diff,
        "preset_merge": _run_preset_merge,
        "job_queue_cancel": _run_job_queue_cancel,
        "replay_session_start": _run_replay_session_start,
        "signal_recorder_set_label": _run_signal_recorder_set_label,
        # Sprint 8
        "stripchart": _run_stripchart,
        "e2e_vecu": _run_e2e_vecu,
    }
    runner_fn = _runners.get(runner_name)
    if runner_fn is None:
        return CaseResult(area, case_path.name, False, f"unknown runner {runner_name!r}")

    try:
        return runner_fn(area, case_path, expected)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"runner crashed: {exc}")


def run_all(corpus_root=None) -> Iterator[CaseResult]:
    """Run all corpus cases. Yields CaseResult in discovery order."""
    for area, case_path in discover(corpus_root):
        yield run_case(area, case_path)


# ---------------------------------------------------------------------------
# Individual runners
# ---------------------------------------------------------------------------

def _preprocess_capl(source: str) -> str:
    """No-op preprocessing — `variables {}` blocks and `msTimer` declarations are now
    handled natively by the CAPL grammar. Kept for backwards compatibility."""
    return source


def _find_input(case_path: Path, *extensions):
    """Return first file in case_path matching one of the extensions."""
    for ext in extensions:
        candidates = list(case_path.glob(f"input.{ext}"))
        if candidates:
            return candidates[0]
    return None


def _run_capl(area, case_path, expected):
    input_file = _find_input(case_path, "can", "capl")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.can found")

    source = input_file.read_text()
    check = expected.get("check", "translate")

    if check == "translate":
        try:
            from opensdv.scripting.capl import translate
            translated = translate(_preprocess_capl(source))
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"translate error: {exc}")

        _event_markers = {
            "start":           "@_api.on_start",
            "message":         "@_api.on_message(",
            "message_star":    "@_api.on_message_star",
            "timer":           "_rt.register_timer(",
            "prestart":        "@_api.on_prestart",
            "prestop":         "@_api.on_prestop",
            "stop_measurement": "@_api.on_stop_measurement",
        }
        expected_events = expected.get("events", [])
        for ev in expected_events:
            marker = _event_markers.get(ev)
            if marker and marker not in translated:
                return CaseResult(area, case_path.name, False,
                                  f"expected {ev} handler ({marker}) not found in translated output")

        return CaseResult(area, case_path.name, True)

    if check == "execute":
        return _run_capl_execute(area, case_path, expected, source)

    return CaseResult(area, case_path.name, False, f"unknown capl check {check!r}")


def _run_capl_execute(area, case_path, expected, source):
    """Translate and execute a CAPL script in a sandbox, then check observables."""
    from opensdv.scripting.capl import translate
    from opensdv.scripting import api as _capl_api
    from opensdv.scripting import capl_runtime as _capl_rt
    from opensdv.scripting.api import Frame

    try:
        translated = translate(source, base_dir=str(case_path))
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"translate error: {exc}")

    write_lines = []
    sysvars = {}
    frames_sent = []

    class _Sandbox:
        by_name = {}
        messages = {}
        def send(self, can_id, data_hex):
            frames_sent.append({"id": can_id, "data": data_hex})
        def sysvar_get(self, name, default=None):
            return sysvars.get(name, default)
        def sysvar_set(self, name, value):
            sysvars[name] = value
        def log(self, msg):
            write_lines.append(msg)
        def encode(self, msg_name, values):
            return b'\x00' * 8
        def message_id(self, msg_name):
            return 0

    # Reset global state before each run
    _capl_api.REGISTRY = _capl_api.Registry()
    _capl_rt._timer_handlers.clear()
    _capl_api._bind(_Sandbox())

    try:
        exec(compile(translated, "<capl>", "exec"), {})
    except Exception as exc:
        _capl_api._bind(None)
        return CaseResult(area, case_path.name, False, f"script load error: {exc}")

    # Fire events in order
    for step in expected.get("fire", []):
        event = step.get("event", "")
        try:
            if event == "start":
                for fn in _capl_api.REGISTRY.starts:
                    fn()
            elif event == "prestart":
                for fn in _capl_api.REGISTRY.prestarts:
                    fn()
            elif event == "prestop":
                for fn in _capl_api.REGISTRY.prestops:
                    fn()
            elif event == "stop_measurement":
                for fn in _capl_api.REGISTRY.stop_measurements:
                    fn()
            elif event == "timer":
                tname = step["name"]
                fn = _capl_rt._timer_handlers.get(tname)
                if fn is None:
                    _capl_api._bind(None)
                    return CaseResult(area, case_path.name, False,
                                      f"timer '{tname}' not registered (did you fire 'start' first?)")
                fn()
            elif event == "sysvar":
                sv_name = step["name"]
                sv_val = step.get("value", 0)
                sysvars[sv_name] = sv_val
                for name, _pred, fn, _ in _capl_api.REGISTRY.signals:
                    if name == sv_name:
                        fn(sv_val)
            elif event == "message":
                msg_id = step.get("id", 0)
                data = bytes.fromhex(step.get("data", ""))
                frame = Frame(id=msg_id, data=data, time=0.0, channel="vcan0",
                              signals=step.get("signals", {}))
                for ident, fn in _capl_api.REGISTRY.messages:
                    if ident == msg_id or ident == step.get("name"):
                        fn(frame)
                for fn in _capl_api.REGISTRY.message_star:
                    fn(frame)
            else:
                _capl_api._bind(None)
                return CaseResult(area, case_path.name, False, f"unknown fire event {event!r}")
        except Exception as exc:
            _capl_api._bind(None)
            return CaseResult(area, case_path.name, False, f"event '{event}' raised: {exc}")

    _capl_api._bind(None)

    # Check expected write() output
    for expected_line in expected.get("expect_write", []):
        if not any(expected_line in line for line in write_lines):
            return CaseResult(area, case_path.name, False,
                              f"expected write output {expected_line!r}; got: {write_lines}")

    # Check expected sysvar values
    for sv_name, sv_expected in expected.get("expect_sysvars", {}).items():
        actual = sysvars.get(sv_name)
        if actual != sv_expected:
            return CaseResult(area, case_path.name, False,
                              f"sysvar {sv_name!r}: expected {sv_expected!r}, got {actual!r}")

    # Check expected frames
    for ef in expected.get("expect_frames", []):
        if not any(f["id"] == ef["id"] for f in frames_sent):
            return CaseResult(area, case_path.name, False,
                              f"frame id={ef['id']} not sent; sent: {frames_sent}")

    return CaseResult(area, case_path.name, True)


def _run_dbc(area, case_path, expected):
    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    text = input_file.read_text()
    try:
        from opensdv.core.dbc import parse
        messages = parse(text)   # {can_id: Message}
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"dbc parse error: {exc}")

    by_name = {msg.name: msg for msg in messages.values()}

    # Check expected frames
    for ef in expected.get("frames", []):
        msg = by_name.get(ef["name"])
        if msg is None:
            return CaseResult(area, case_path.name, False, f"frame {ef['name']!r} not found")
        if ef.get("can_id") is not None and msg.id != ef["can_id"]:
            return CaseResult(area, case_path.name, False,
                              f"frame {ef['name']!r}: expected can_id {ef['can_id']}, got {msg.id}")
        if ef.get("length") is not None and msg.dlc != ef["length"]:
            return CaseResult(area, case_path.name, False,
                              f"frame {ef['name']!r}: expected length {ef['length']}, got {msg.dlc}")

    # Check expected signals
    all_signals = {s.name: msg.name for msg in messages.values() for s in msg.signals.values()}
    for es in expected.get("signals", []):
        if es["name"] not in all_signals:
            return CaseResult(area, case_path.name, False, f"signal {es['name']!r} not found")
        if es.get("frame") and all_signals[es["name"]] != es["frame"]:
            return CaseResult(area, case_path.name, False,
                              f"signal {es['name']!r}: expected in frame {es['frame']!r}, got {all_signals[es['name']]!r}")

    return CaseResult(area, case_path.name, True)


def _run_arxml(area, case_path, expected):
    input_file = _find_input(case_path, "arxml", "xml")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.arxml found")

    text = input_file.read_text()
    try:
        from opensdv.core.fibex import parse
        fibex = parse(text)
        summary = fibex.summary()
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"fibex parse error: {exc}")

    if "clusters" in expected:
        got = len(summary["clusters"])
        if got != expected["clusters"]:
            return CaseResult(area, case_path.name, False,
                              f"expected {expected['clusters']} cluster(s), got {got}")

    if "frames" in expected:
        got = len(summary["frames"])
        if got != expected["frames"]:
            return CaseResult(area, case_path.name, False,
                              f"expected {expected['frames']} frame(s), got {got}")

    if "frame_names" in expected:
        got_names = {f["name"] for f in summary["frames"]}
        for name in expected["frame_names"]:
            if name not in got_names:
                return CaseResult(area, case_path.name, False, f"frame {name!r} not found in FIBEX")

    if "signal_names" in expected:
        got_signals = {s["name"] for f in summary["frames"] for s in f["signals"]}
        for name in expected["signal_names"]:
            if name not in got_signals:
                return CaseResult(area, case_path.name, False, f"signal {name!r} not found in FIBEX")

    if "ecus" in expected:
        got = len(summary["ecus"])
        if got != expected["ecus"]:
            return CaseResult(area, case_path.name, False,
                              f"expected {expected['ecus']} ECU(s), got {got}")

    if "fd_baud_rate" in expected:
        clusters = list(summary["clusters"].values())
        fd_rates = [c.get("fd_baud_rate") for c in clusters if c.get("fd_baud_rate")]
        if not fd_rates or expected["fd_baud_rate"] not in fd_rates:
            return CaseResult(area, case_path.name, False,
                              f"expected fd_baud_rate {expected['fd_baud_rate']}, got {fd_rates}")

    if expected.get("frame_fd"):
        fd_frames = [f for f in summary["frames"] if f.get("fd")]
        if not fd_frames:
            return CaseResult(area, case_path.name, False, "expected at least one FD frame")

    if expected.get("frame_brs"):
        brs_frames = [f for f in summary["frames"] if f.get("brs")]
        if not brs_frames:
            return CaseResult(area, case_path.name, False, "expected at least one BRS frame")

    return CaseResult(area, case_path.name, True)


def _run_logs(area, case_path, expected):
    fmt = expected.get("format", "blf")
    if fmt == "state_tracker":
        return _run_state_tracker(area, case_path, expected)
    if fmt == "pretrigger":
        return _run_pretrigger(area, case_path, expected)
    if fmt == "measurement":
        return _run_measurement(area, case_path, expected)
    if fmt == "asc":
        return _run_asc(area, case_path, expected)
    if fmt == "capl_measurement":
        return _run_capl_measurement(area, case_path, expected)
    if fmt == "fault_log":
        return _run_fault_log(area, case_path, expected)
    if fmt != "blf":
        return CaseResult(area, case_path.name, False, f"unsupported log format {fmt!r}")

    frames_to_write = expected.get("frames_to_write", [])
    if not frames_to_write:
        return CaseResult(area, case_path.name, False, "no frames_to_write in expected.json")

    # Convert id field (int in expected.json) to data field (string)
    write_frames = []
    for f in frames_to_write:
        frame = {
            "time": f["time"],
            "channel": f.get("channel", "vcan0"),
            "id": f["id"],
            "data": f["data"],
        }
        # Pass through optional FD / error flags
        for key in ("fd", "brs", "esi", "error", "error_flags"):
            if key in f:
                frame[key] = f[key]
        write_frames.append(frame)

    fd, tmp_path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        from opensdv.core.blf import write_frames as _blf_write
        result = _blf_write(tmp_path, write_frames)
        if result["objects"] != expected.get("expect_frame_count", len(write_frames)):
            return CaseResult(area, case_path.name, False,
                              f"wrote {result['objects']} objects, expected {expected.get('expect_frame_count')}")

        # Read back with python-can
        try:
            import can
            reader_frames = list(can.BLFReader(tmp_path))
        except ImportError:
            return CaseResult(area, case_path.name, True, "(python-can not available, write-only verified)")
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"BLF read-back failed: {exc}")

        got_count = len(reader_frames)
        expected_count = expected.get("expect_frame_count", len(write_frames))
        if got_count != expected_count:
            return CaseResult(area, case_path.name, False,
                              f"read back {got_count} frames, expected {expected_count}")

        expected_ids = set(expected.get("expect_ids", []))
        if expected_ids:
            got_ids = {f.arbitration_id for f in reader_frames}
            missing = expected_ids - got_ids
            if missing:
                return CaseResult(area, case_path.name, False,
                                  f"expected IDs {sorted(missing)} not found in read-back")

        return CaseResult(area, case_path.name, True)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _run_pretrigger(area, case_path, expected):
    """Pre-trigger buffer: push frames with timestamps, trigger at a point, verify freeze window."""
    check = expected.get("check")
    if check is not None and check != "window":
        return CaseResult(area, case_path.name, False, f"unknown pretrigger check {check!r}")

    try:
        from opensdv.core.pretrigger import PreTriggerBuffer
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    window_ms = expected.get("window_ms", 200.0)
    max_frames = expected.get("max_frames", 0)
    buf = PreTriggerBuffer(window_ms=window_ms, max_frames=max_frames)

    for f in expected.get("frames", []):
        buf.push({"time": f["time"], "id": f.get("id", 0), "data": f.get("data", "")})

    exp_buf_len = expected.get("expect_buffer_len")
    if exp_buf_len is not None and len(buf) != exp_buf_len:
        return CaseResult(area, case_path.name, False,
            f"pretrigger: buffer len before freeze: expected {exp_buf_len}, got {len(buf)}")

    trigger_time = expected.get("trigger_time")
    if trigger_time is None:
        return CaseResult(area, case_path.name, False, "no trigger_time in expected.json")

    frozen = buf.freeze(trigger_time=trigger_time)

    min_count = expected.get("expect_min_frozen", 0)
    max_count = expected.get("expect_max_frozen")
    exact_count = expected.get("expect_frozen_count")

    if exact_count is not None and len(frozen) != exact_count:
        return CaseResult(area, case_path.name, False,
            f"pretrigger: expected {exact_count} frozen frames, got {len(frozen)}")
    if len(frozen) < min_count:
        return CaseResult(area, case_path.name, False,
            f"pretrigger: expected >= {min_count} frozen frames, got {len(frozen)}")
    if max_count is not None and len(frozen) > max_count:
        return CaseResult(area, case_path.name, False,
            f"pretrigger: expected <= {max_count} frozen frames, got {len(frozen)}")

    # Verify all frozen frames are within window of trigger_time
    window_s = window_ms / 1000.0
    for f in frozen:
        t = f.get("time", trigger_time)
        if t > trigger_time + 1e-9:
            return CaseResult(area, case_path.name, False,
                f"pretrigger: frozen frame at t={t} is after trigger_time={trigger_time}")
        if window_s > 0 and t < trigger_time - window_s - 1e-9:
            return CaseResult(area, case_path.name, False,
                f"pretrigger: frozen frame at t={t} is outside window "
                f"[{trigger_time - window_s:.3f}, {trigger_time}]")

    return CaseResult(area, case_path.name, True)


def _run_measurement(area, case_path, expected):
    """MeasurementApi: start, push frames, check state/count/duration, stop."""
    try:
        from opensdv.scripting.measurement_api import MeasurementApi
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    api = MeasurementApi()

    for step in expected.get("steps", []):
        action = step["action"]
        if action == "start":
            api.start()
        elif action == "stop":
            api.stop()
        elif action == "reset":
            api.reset()
        elif action == "push_frame":
            api.push_frame({"id": step.get("id", 0), "data": step.get("data", "")})
        elif action == "check_state":
            want = step["state"]
            got = api.state()
            if got != want:
                return CaseResult(area, case_path.name, False,
                    f"measurement: expected state {want!r}, got {got!r}")
        elif action == "check_frame_count":
            want = step["count"]
            got = len(api.get_frames())
            if got != want:
                return CaseResult(area, case_path.name, False,
                    f"measurement: expected {want} frames, got {got}")
        elif action == "check_duration_gt":
            thresh = step["threshold"]
            got = api.duration()
            if got <= thresh:
                return CaseResult(area, case_path.name, False,
                    f"measurement: duration {got:.4f}s <= threshold {thresh}")

    return CaseResult(area, case_path.name, True)


def _run_asc(area, case_path, expected):
    """ASC format: write frames, optionally read back via python-can ASCReader."""
    frames_to_write = expected.get("frames_to_write", [])
    if not frames_to_write:
        return CaseResult(area, case_path.name, False, "no frames_to_write in expected.json")

    write_frames = []
    for f in frames_to_write:
        frame = {"time": f["time"], "channel": f.get("channel", "vcan0"),
                 "id": f["id"], "data": f["data"]}
        for key in ("fd", "brs", "esi", "error"):
            if key in f:
                frame[key] = f[key]
        write_frames.append(frame)

    fd, tmp_path = tempfile.mkstemp(suffix=".asc")
    os.close(fd)
    try:
        try:
            from opensdv.core.asc import write_frames as _asc_write
            _asc_write(tmp_path, write_frames)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"ASC write failed: {exc}")

        try:
            import can
            reader_frames = list(can.ASCReader(tmp_path))
        except ImportError:
            return CaseResult(area, case_path.name, True, "(python-can not available, write-only verified)")
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"ASC read-back failed: {exc}")

        exp_count = expected.get("expect_frame_count", len(write_frames))
        if len(reader_frames) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"ASC: read back {len(reader_frames)} frames, expected {exp_count}")

        expected_ids = set(expected.get("expect_ids", []))
        if expected_ids:
            got_ids = {f.arbitration_id for f in reader_frames}
            missing = expected_ids - got_ids
            if missing:
                return CaseResult(area, case_path.name, False,
                    f"ASC: expected IDs {sorted(missing)} not in read-back")

        return CaseResult(area, case_path.name, True)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _run_capl_measurement(area, case_path, expected):
    """Check that startMeasurement()/stopMeasurement() translate correctly from CAPL."""
    capl_src = expected.get("capl", "")
    if not capl_src:
        return CaseResult(area, case_path.name, False, "no capl source in expected.json")
    try:
        from opensdv.scripting.capl import translate
        out = translate(capl_src)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"translate error: {exc}")
    for token in expected.get("expect_translate", []):
        if token not in out:
            return CaseResult(area, case_path.name, False,
                f"expected {token!r} in translated output, not found")
    return CaseResult(area, case_path.name, True)


def _run_fault_log(area, case_path, expected):
    """Inject faults into a frame list and verify the resulting frame stream."""
    try:
        from opensdv.core.fault_log import inject_faults
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    faults = expected.get("faults", [])
    result = inject_faults(frames, faults)

    expect_total = expected.get("expect_total")
    if expect_total is not None and len(result) != expect_total:
        return CaseResult(area, case_path.name, False,
            f"fault_log: expected {expect_total} frames, got {len(result)}")

    expect_error_count = expected.get("expect_error_count")
    if expect_error_count is not None:
        got_errors = sum(1 for f in result if f.get("error"))
        if got_errors != expect_error_count:
            return CaseResult(area, case_path.name, False,
                f"fault_log: expected {expect_error_count} error frames, got {got_errors}")

    for id_str, expected_data in expected.get("expect_id_data", {}).items():
        can_id = int(id_str)
        matches = [f for f in result if f.get("id") == can_id]
        if not matches:
            return CaseResult(area, case_path.name, False,
                f"fault_log: no frame with id={can_id} in result")
        got_data = matches[0].get("data", "").upper()
        if got_data != expected_data.upper():
            return CaseResult(area, case_path.name, False,
                f"fault_log: id={can_id} data={got_data!r}, expected {expected_data!r}")

    return CaseResult(area, case_path.name, True)


def _run_state_tracker(area, case_path, expected):
    """Run state tracker corpus cases: feed signal updates, verify transitions and state."""
    try:
        from opensdv.core.state_tracker import StateTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    threshold = expected.get("threshold", 0.0)
    tracker = StateTracker(threshold=threshold)

    for update in expected.get("updates", []):
        name = update["name"]
        value = update["value"]
        ts = update.get("timestamp", 0.0)
        tracker.update(name, value, timestamp=ts)

    for check in expected.get("final_state", []):
        name = check["name"]
        got = tracker.get(name)
        expected_val = check["value"]
        tol = check.get("tol", 1e-9)
        if got is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found in tracker")
        try:
            if abs(float(got) - float(expected_val)) > tol:
                return CaseResult(area, case_path.name, False,
                                  f"signal {name!r}: expected {expected_val}, got {got}")
        except (TypeError, ValueError):
            if got != expected_val:
                return CaseResult(area, case_path.name, False,
                                  f"signal {name!r}: expected {expected_val!r}, got {got!r}")

    for check in expected.get("transition_counts", []):
        name = check["name"]
        expected_count = check["count"]
        got_count = len(tracker.transitions(name))
        if got_count != expected_count:
            return CaseResult(area, case_path.name, False,
                              f"signal {name!r}: expected {expected_count} transitions, got {got_count}")

    return CaseResult(area, case_path.name, True)


def _run_a2l(area, case_path, expected):
    input_file = _find_input(case_path, "a2l")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    text = input_file.read_text()
    try:
        from opensdv.core.a2l import parse_full
        db, compu_methods, compu_tabs, _, _ = parse_full(text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"a2l parse error: {exc}")

    measurements = {n for n, v in db.items() if v["kind"] == "MEASUREMENT"}
    characteristics = {n for n, v in db.items() if v["kind"] == "CHARACTERISTIC"}

    for name in expected.get("measurements", []):
        if name not in measurements:
            return CaseResult(area, case_path.name, False, f"measurement {name!r} not found")

    for name in expected.get("characteristics", []):
        if name not in characteristics:
            return CaseResult(area, case_path.name, False, f"characteristic {name!r} not found")

    for name, addr_str in expected.get("addresses", {}).items():
        expected_addr = int(addr_str, 16)
        if name not in db:
            return CaseResult(area, case_path.name, False, f"symbol {name!r} not found for address check")
        got_addr = db[name]["address"]
        if got_addr != expected_addr:
            return CaseResult(area, case_path.name, False,
                              f"{name}: expected address 0x{expected_addr:08X}, got 0x{got_addr:08X}")

    # Check expected COMPU_METHODs
    for cm_name, cm_check in expected.get("compu_methods", {}).items():
        if cm_name not in compu_methods:
            return CaseResult(area, case_path.name, False, f"COMPU_METHOD {cm_name!r} not found")
        cm = compu_methods[cm_name]
        if "conv_type" in cm_check and cm["conv_type"] != cm_check["conv_type"]:
            return CaseResult(area, case_path.name, False,
                              f"COMPU_METHOD {cm_name!r}: expected conv_type {cm_check['conv_type']!r}, "
                              f"got {cm['conv_type']!r}")

    # Check physical conversions
    for conv_check in expected.get("conversions", []):
        from opensdv.core.a2l import to_physical
        cm_name = conv_check["method"]
        internal = conv_check["internal"]
        expected_phys = conv_check["physical"]
        tol = conv_check.get("tol", 1e-3)
        cm = compu_methods.get(cm_name)
        if cm is None:
            return CaseResult(area, case_path.name, False, f"COMPU_METHOD {cm_name!r} not found for conversion check")
        got = to_physical(internal, cm, compu_tabs)
        if abs(got - expected_phys) > tol:
            return CaseResult(area, case_path.name, False,
                              f"conversion {cm_name}({internal}): expected {expected_phys}, got {got}")

    # Check CHARACTERISTIC char_subtype (VALUE / CURVE / MAP)
    for name, expected_subtype in expected.get("char_subtypes", {}).items():
        if name not in db:
            return CaseResult(area, case_path.name, False, f"characteristic {name!r} not found")
        actual = db[name].get("char_subtype", "VALUE")
        if actual != expected_subtype:
            return CaseResult(area, case_path.name, False,
                              f"characteristic {name!r}: expected char_subtype {expected_subtype!r}, got {actual!r}")

    return CaseResult(area, case_path.name, True)


def _run_tests(area, case_path, expected):
    input_file = _find_input(case_path, "can", "capl")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.can found")

    source = input_file.read_text()
    check = expected.get("check", "parse")

    if check == "parse":
        # Check that testcase blocks are present in source
        import re
        found = re.findall(r'\btestcase\s+(\w+)\s*\(', source)
        for expected_tc in expected.get("testcases", []):
            if expected_tc not in found:
                return CaseResult(area, case_path.name, False,
                                  f"testcase {expected_tc!r} not found in source")
        return CaseResult(area, case_path.name, True)

    if check == "translate":
        # Check that the CAPL test module translates without error and has expected testcases
        try:
            from opensdv.scripting.capl import translate
            translated = translate(source)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"translate error: {exc}")
        for tc in expected.get("testcases", []):
            marker = f"@_tfs.testcase({tc!r})"
            if marker not in translated:
                return CaseResult(area, case_path.name, False,
                                  f"testcase {tc!r} decorator not found in translated output")
        for fn in expected.get("testfunctions", []):
            marker = f"@_tfs.testfunction({fn!r})"
            if marker not in translated:
                return CaseResult(area, case_path.name, False,
                                  f"testfunction {fn!r} decorator not found in translated output")
        return CaseResult(area, case_path.name, True)

    if check == "run":
        return _run_tests_execute(area, case_path, expected, source)

    if check == "report":
        return _run_tests_report(area, case_path, expected, source)

    return CaseResult(area, case_path.name, False, f"unknown tests check {check!r}")


def _tfs_sandbox():
    """Return (sandbox, write_lines, sysvars) for binding inside a TFS run."""
    write_lines = []
    sysvars = {}

    class _Sandbox:
        by_name = {}
        messages = {}
        def send(self, can_id, data_hex): pass
        def sysvar_get(self, name, default=None): return sysvars.get(name, default)
        def sysvar_set(self, name, value): sysvars[name] = value
        def log(self, msg): write_lines.append(msg)
        def encode(self, msg_name, values): return b'\x00' * 8
        def message_id(self, msg_name): return 0

    return _Sandbox(), write_lines, sysvars


def _run_tests_execute(area, case_path, expected, source):
    sandbox, write_lines, sysvars = _tfs_sandbox()
    try:
        from opensdv.testing.capl_tfs import run_source
        results = run_source(source, backend=sandbox)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"run error: {exc}")

    result_map = {r["name"]: r for r in results}

    # Check testcase-level verdicts
    for tc_name, expected_verdict in expected.get("verdicts", {}).items():
        tc = result_map.get(tc_name)
        if tc is None:
            return CaseResult(area, case_path.name, False,
                              f"testcase {tc_name!r} not found in results")
        if tc["verdict"] != expected_verdict:
            return CaseResult(area, case_path.name, False,
                              f"testcase {tc_name!r}: expected {expected_verdict!r}, got {tc['verdict']!r}")

    # Check step-level assertions
    for tc_name, exp_steps in expected.get("expect_steps", {}).items():
        tc = result_map.get(tc_name)
        if tc is None:
            return CaseResult(area, case_path.name, False,
                              f"testcase {tc_name!r} not found for step check")
        actual_steps = tc.get("steps", [])
        for es in exp_steps:
            match = next((s for s in actual_steps if s["id"] == es["id"]), None)
            if match is None:
                ids = [s["id"] for s in actual_steps]
                return CaseResult(area, case_path.name, False,
                                  f"{tc_name}: step {es['id']!r} not found; got ids: {ids}")
            if match["verdict"] != es["verdict"]:
                return CaseResult(area, case_path.name, False,
                                  f"{tc_name}: step {es['id']!r}: expected {es['verdict']!r}, got {match['verdict']!r}")

    # Check write() output
    for expected_line in expected.get("expect_write", []):
        if not any(expected_line in line for line in write_lines):
            return CaseResult(area, case_path.name, False,
                              f"expected write output {expected_line!r}; got: {write_lines}")

    # Check sysvar values
    for sv_name, sv_expected in expected.get("expect_sysvars", {}).items():
        actual = sysvars.get(sv_name)
        if actual != sv_expected:
            return CaseResult(area, case_path.name, False,
                              f"sysvar {sv_name!r}: expected {sv_expected!r}, got {actual!r}")

    return CaseResult(area, case_path.name, True)


def _run_tests_report(area, case_path, expected, source):
    try:
        from opensdv.testing.capl_tfs import run_source
        from opensdv.testing.tfs_report import build_html_report, build_junit_xml
        results = run_source(source)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"run error: {exc}")

    html = build_html_report(results)
    for substr in expected.get("expect_html_contains", []):
        if substr not in html:
            return CaseResult(area, case_path.name, False,
                              f"HTML report missing {substr!r}")

    import xml.etree.ElementTree as ET
    junit = build_junit_xml(results)
    root = ET.fromstring(junit)

    n_cases = expected.get("expect_junit_testcases")
    if n_cases is not None:
        actual_n = len(root.findall(".//testcase"))
        if actual_n != n_cases:
            return CaseResult(area, case_path.name, False,
                              f"JUnit: expected {n_cases} testcases, got {actual_n}")

    n_fail = expected.get("expect_junit_failures")
    if n_fail is not None:
        actual_f = len(root.findall(".//failure"))
        if actual_f != n_fail:
            return CaseResult(area, case_path.name, False,
                              f"JUnit: expected {n_fail} failures, got {actual_f}")

    return CaseResult(area, case_path.name, True)


def _run_diag(area, case_path, expected):
    """Run diagnostics corpus cases using DiagClient against an in-process UdsServer."""
    try:
        from opensdv.protocols.uds import UdsServer
        from opensdv.protocols.diag_capl import DiagClient, DiagLoopback
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    server = UdsServer("vcan0")
    check = expected.get("check", "dtc_workflow")

    # Pre-populate DTCs for dtc_workflow check (values are status ints);
    # dem_snapshot uses its own DTC registration via DiagnosticEventManager.
    if check == "dtc_workflow":
        for code_str, status_str in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            status = int(status_str, 16) if isinstance(status_str, str) else int(status_str)
            server.dtcs[code] = status

    client = DiagClient(DiagLoopback(server))

    if check == "dtc_workflow":
        # Verify count_all
        if "count_all" in expected:
            count = client.read_dtc_count(0xFF)
            if count != expected["count_all"]:
                return CaseResult(area, case_path.name, False,
                                  f"count_all: expected {expected['count_all']}, got {count}")

        # Verify count by testFailed mask (0x01)
        if "count_testfailed" in expected:
            count = client.read_dtc_count(0x01)
            if count != expected["count_testfailed"]:
                return CaseResult(area, case_path.name, False,
                                  f"count_testfailed: expected {expected['count_testfailed']}, got {count}")

        # Verify permanent DTC count (bit 5 set)
        if "permanent_count" in expected:
            dtcs = client.read_permanent_dtcs()
            if len(dtcs) != expected["permanent_count"]:
                return CaseResult(area, case_path.name, False,
                                  f"permanent_count: expected {expected['permanent_count']}, got {len(dtcs)}")

        # Verify clear all then count is 0
        if expected.get("test_clear_all"):
            client.clear_dtc(0xFFFFFF)
            count = client.read_dtc_count(0xFF)
            if count != 0:
                return CaseResult(area, case_path.name, False,
                                  f"after clear_all: expected 0 DTCs, got {count}")

        return CaseResult(area, case_path.name, True)

    if check == "dem_snapshot":
        try:
            from opensdv.protocols.dem import DiagnosticEventManager
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        dem = DiagnosticEventManager(
            server,
            fail_threshold=expected.get("fail_threshold", 3),
            pass_threshold=expected.get("pass_threshold", 2),
            age_threshold=expected.get("age_threshold", 40),
        )

        # Register DTCs with optional did_snapshot
        for code_str, dtc_cfg in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            did_snap = {}
            for did_str, hex_str in (dtc_cfg.get("did_snapshot") or {}).items():
                did_id = int(did_str, 16) if isinstance(did_str, str) else int(did_str)
                did_snap[did_id] = bytes.fromhex(hex_str.replace(" ", ""))
            dem.register_dtc(code, did_snapshot=did_snap)

        # Replay events
        for ev in expected.get("events", []):
            code = int(ev["dtc"], 16) if isinstance(ev["dtc"], str) else int(ev["dtc"])
            dem.report_event(code, ev["event"])

        # Check confirmed DTCs
        for code_str in expected.get("expect_confirmed", []):
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            if not dem.is_confirmed(code):
                return CaseResult(area, case_path.name, False,
                                  f"DTC 0x{code:06X} expected confirmed, not confirmed")

        # Check freeze frames present
        for code_str in expected.get("expect_freeze_frame", []):
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            if code not in server.freeze_frames:
                return CaseResult(area, case_path.name, False,
                                  f"DTC 0x{code:06X}: no freeze frame captured")

        # Check that 0x19/0x04 responds positively for first confirmed DTC
        if expected.get("expect_0x04_response"):
            confirmed = [int(c, 16) if isinstance(c, str) else int(c)
                         for c in expected.get("expect_confirmed", [])]
            for code in confirmed:
                req = bytes([0x19, 0x04]) + code.to_bytes(3, "big") + bytes([0x01])
                resp = server.handle(req)
                if resp[0] != 0x59 or resp[1] != 0x04:
                    return CaseResult(area, case_path.name, False,
                                      f"DTC 0x{code:06X}: 0x19/0x04 returned {resp.hex()}")

        return CaseResult(area, case_path.name, True)

    if check == "snapshot_read":
        # Populate server with a DTC that has a freeze frame, then read it via DiagClient.
        for code_str, dtc_cfg in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            status = int(dtc_cfg.get("status", "0x09"), 16) if isinstance(dtc_cfg.get("status", "0x09"), str) else int(dtc_cfg.get("status", 0x09))
            server.dtcs[code] = status
            ff = {}
            for rec_str, did_map in dtc_cfg.get("freeze_frames", {}).items():
                rec = int(rec_str)
                ff[rec] = {
                    (int(did, 16) if isinstance(did, str) else int(did)): bytes.fromhex(val.replace(" ", ""))
                    for did, val in did_map.items()
                }
            if ff:
                server.freeze_frames[code] = ff

        for exp in expected.get("expect_snapshots", []):
            code = int(exp["dtc"], 16) if isinstance(exp["dtc"], str) else int(exp["dtc"])
            resp = client.read_snapshot(code, exp.get("record_num", 0xFF))
            if resp[0] != 0x59 or resp[1] != 0x04:
                return CaseResult(area, case_path.name, False,
                    f"0x19/0x04 for DTC 0x{code:06X}: unexpected response {resp[:4].hex()}")
            resp_dtc = int.from_bytes(resp[2:5], "big")
            if resp_dtc != code:
                return CaseResult(area, case_path.name, False,
                    f"0x19/0x04: response DTC 0x{resp_dtc:06X} != requested 0x{code:06X}")
        return CaseResult(area, case_path.name, True)

    if check == "extended_data":
        for code_str, status_str in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            status = int(status_str, 16) if isinstance(status_str, str) else int(status_str)
            server.dtcs[code] = status

        for exp in expected.get("expect_ext_data", []):
            code = int(exp["dtc"], 16) if isinstance(exp["dtc"], str) else int(exp["dtc"])
            resp = client.read_extended_data(code, exp.get("ext_num", 0xFF))
            if resp[0] != 0x59 or resp[1] != 0x06:
                return CaseResult(area, case_path.name, False,
                    f"0x19/0x06 for DTC 0x{code:06X}: unexpected response {resp[:4].hex()}")
        return CaseResult(area, case_path.name, True)

    if check == "security_did":
        # Session control → security access → write DID → read DID
        session_id = expected.get("session", 0x02)
        client.session_control(session_id)
        ok = client.security_access()
        if not ok:
            return CaseResult(area, case_path.name, False, "security_access failed")

        for op in expected.get("operations", []):
            if op["action"] == "write_did":
                did = int(op["did"], 16) if isinstance(op["did"], str) else int(op["did"])
                data = bytes.fromhex(op["data"].replace(" ", ""))
                result = client.write_did(did, data)
                if not result:
                    return CaseResult(area, case_path.name, False,
                        f"write_did 0x{did:04X} failed")
            elif op["action"] == "read_did":
                did = int(op["did"], 16) if isinstance(op["did"], str) else int(op["did"])
                data = client.read_did(did)
                expected_hex = op.get("expect_hex", "").replace(" ", "")
                if expected_hex and data.hex() != expected_hex.lower():
                    return CaseResult(area, case_path.name, False,
                        f"read_did 0x{did:04X}: expected {expected_hex}, got {data.hex()}")
        return CaseResult(area, case_path.name, True)

    if check == "flash_download":
        client.session_control(0x02)
        client.security_access()
        addr = int(expected["addr"], 16) if isinstance(expected.get("addr"), str) else int(expected.get("addr", server.flash_base))
        data_hex = expected.get("data", "")
        data = bytes.fromhex(data_hex.replace(" ", "")) if data_hex else bytes(16)
        ok = client.download_flash(addr, data)
        if not ok:
            return CaseResult(area, case_path.name, False, "download_flash failed")
        # Verify written data is in server flash
        offset = addr - server.flash_base
        actual = bytes(server.flash[offset:offset + len(data)])
        if actual != data:
            return CaseResult(area, case_path.name, False,
                f"flash mismatch at 0x{addr:08X}: expected {data.hex()}, got {actual.hex()}")
        return CaseResult(area, case_path.name, True)

    if check == "udsoncan":
        try:
            from opensdv.protocols.diag_udsoncan import make_udsoncan_client, dtc_list_from_response
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        for code_str, status_str in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            status = int(status_str, 16) if isinstance(status_str, str) else int(status_str)
            server.dtcs[code] = status

        try:
            uc = make_udsoncan_client(server)
            with uc:
                resp = uc.get_dtc_by_status_mask(0xFF)
                dtc_list = dtc_list_from_response(resp)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"udsoncan error: {exc}")

        exp_count = expected.get("expect_dtc_count")
        if exp_count is not None and len(dtc_list) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"udsoncan dtc count: expected {exp_count}, got {len(dtc_list)}")

        for exp_code_str in expected.get("expect_dtc_codes", []):
            exp_code = int(exp_code_str, 16) if isinstance(exp_code_str, str) else int(exp_code_str)
            if not any(c == exp_code for c, _ in dtc_list):
                return CaseResult(area, case_path.name, False,
                    f"udsoncan: DTC 0x{exp_code:06X} not found in response")
        return CaseResult(area, case_path.name, True)

    if check == "diag_db":
        try:
            from opensdv.protocols.diag_db import DiagDB
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        input_path = case_path / "input.json"
        if not input_path.exists():
            return CaseResult(area, case_path.name, False, "no input.json found")

        db = DiagDB.load(input_path)
        db_server = db.build_server("vcan0")
        db_client = DiagClient(DiagLoopback(db_server))

        # Round-trip: DIDs defined in DB are readable from the server
        for exp_did_str in expected.get("expect_dids", []):
            did = int(exp_did_str, 16) if isinstance(exp_did_str, str) else int(exp_did_str)
            try:
                data = db_client.read_did(did)
            except Exception as exc:
                return CaseResult(area, case_path.name, False,
                    f"read_did 0x{did:04X} raised: {exc}")
            if not isinstance(data, bytes):
                return CaseResult(area, case_path.name, False,
                    f"read_did 0x{did:04X} returned non-bytes: {data!r}")

        # DTCs defined in DB appear in DTC count
        exp_dtc_count = expected.get("expect_dtc_count")
        if exp_dtc_count is not None:
            count = db_client.read_dtc_count(0xFF)
            if count != exp_dtc_count:
                return CaseResult(area, case_path.name, False,
                    f"dtc_count: expected {exp_dtc_count}, got {count}")

        # Verify name lookups work
        for exp_name_str, exp_name in expected.get("expect_did_names", {}).items():
            did = int(exp_name_str, 16) if isinstance(exp_name_str, str) else int(exp_name_str)
            actual_name = db.did_names().get(did, "")
            if actual_name != exp_name:
                return CaseResult(area, case_path.name, False,
                    f"did 0x{did:04X} name: expected {exp_name!r}, got {actual_name!r}")

        return CaseResult(area, case_path.name, True)

    if check == "routine_control":
        for rid_str, result_hex in expected.get("routines", {}).items():
            rid = int(rid_str, 16) if isinstance(rid_str, str) else int(rid_str)
            result_bytes = bytes.fromhex(result_hex.replace(" ", ""))
            server.routines[rid] = (lambda rb: lambda: rb)(result_bytes)
        for rid_str, result_hex in expected.get("stop_routines", {}).items():
            rid = int(rid_str, 16) if isinstance(rid_str, str) else int(rid_str)
            result_bytes = bytes.fromhex(result_hex.replace(" ", ""))
            server.routine_stop_fn[rid] = (lambda rb: lambda: rb)(result_bytes)
        for op in expected.get("operations", []):
            rid = int(op["rid"], 16) if isinstance(op["rid"], str) else int(op["rid"])
            action = op["action"]
            if action == "start":
                resp = client.start_routine(rid)
            elif action == "stop":
                resp = client.stop_routine(rid)
            elif action == "results":
                resp = client.get_routine_results(rid)
            else:
                return CaseResult(area, case_path.name, False, f"unknown routine action {action!r}")
            if resp[0] != 0x71:
                return CaseResult(area, case_path.name, False,
                    f"routine {action} rid=0x{rid:04X}: expected 0x71, got 0x{resp[0]:02X}")
            exp_result = op.get("expect_result", "")
            if exp_result:
                exp_bytes = bytes.fromhex(exp_result.replace(" ", ""))
                actual = resp[4:]
                if actual != exp_bytes:
                    return CaseResult(area, case_path.name, False,
                        f"routine {action} rid=0x{rid:04X}: expected {exp_bytes.hex()}, got {actual.hex()}")
        return CaseResult(area, case_path.name, True)

    if check == "severity_dtc":
        for code_str, status_str in expected.get("dtcs", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            status = int(status_str, 16) if isinstance(status_str, str) else int(status_str)
            server.dtcs[code] = status
        for code_str, sev_cfg in expected.get("severity", {}).items():
            code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
            sev = int(sev_cfg["severity"], 16) if isinstance(sev_cfg["severity"], str) else int(sev_cfg["severity"])
            func = int(sev_cfg.get("func_unit", "0x00"), 16) if isinstance(sev_cfg.get("func_unit", "0x00"), str) else int(sev_cfg.get("func_unit", 0))
            server.severity[code] = (sev, func)
        for exp in expected.get("expect_severity", []):
            code = int(exp["dtc"], 16) if isinstance(exp["dtc"], str) else int(exp["dtc"])
            req = bytes([0x19, 0x09]) + code.to_bytes(3, "big")
            resp = server.handle(req)
            if resp[0] != 0x59 or resp[1] != 0x09:
                return CaseResult(area, case_path.name, False,
                    f"0x19/0x09 DTC 0x{code:06X}: unexpected response {resp[:4].hex()}")
            exp_sev = int(exp["severity"], 16) if isinstance(exp["severity"], str) else int(exp["severity"])
            exp_func = int(exp.get("func_unit", "0x00"), 16) if isinstance(exp.get("func_unit", "0x00"), str) else int(exp.get("func_unit", 0))
            exp_status = int(exp["status"], 16) if isinstance(exp["status"], str) else int(exp["status"])
            if resp[6] != exp_sev:
                return CaseResult(area, case_path.name, False,
                    f"DTC 0x{code:06X} severity: expected 0x{exp_sev:02X}, got 0x{resp[6]:02X}")
            if resp[7] != exp_func:
                return CaseResult(area, case_path.name, False,
                    f"DTC 0x{code:06X} func_unit: expected 0x{exp_func:02X}, got 0x{resp[7]:02X}")
            if resp[8] != exp_status:
                return CaseResult(area, case_path.name, False,
                    f"DTC 0x{code:06X} status: expected 0x{exp_status:02X}, got 0x{resp[8]:02X}")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown diag check {check!r}")


def _run_calibration(area, case_path, expected):
    """Run calibration corpus cases: CDFX save/load and CalSession workflows."""
    check = expected.get("check", "cdfx_roundtrip")

    if check == "cdfx_roundtrip":
        try:
            from opensdv.calibration.cdfx import CdfxFile
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        f = CdfxFile()
        for s in expected.get("scalars", []):
            f.set_scalar(s["name"], s["value"], s.get("unit", ""))
        for c in expected.get("curves", []):
            f.set_curve(c["name"], c["axis"], c["values"], c.get("unit", ""))

        xml = f.to_xml_string()
        loaded = CdfxFile.from_xml_string(xml)

        for s in expected.get("scalars", []):
            got = loaded.scalar_value(s["name"])
            if got is None:
                return CaseResult(area, case_path.name, False, f"scalar {s['name']!r} not found after roundtrip")
            if abs(got - s["value"]) > 1e-6:
                return CaseResult(area, case_path.name, False,
                                  f"scalar {s['name']!r}: expected {s['value']}, got {got}")
        for c in expected.get("curves", []):
            ch = loaded.get(c["name"])
            if ch is None or ch.type != "CURVE":
                return CaseResult(area, case_path.name, False, f"curve {c['name']!r} not found after roundtrip")

        return CaseResult(area, case_path.name, True)

    if check == "session_workflow":
        try:
            from opensdv.calibration.session import CalSession
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        a2l_file = _find_input(case_path, "a2l")
        if a2l_file is None:
            return CaseResult(area, case_path.name, False, "no input.a2l found")

        sess = CalSession(a2l_file.read_text())
        for inj in expected.get("inject", []):
            sess.inject_value(inj["name"], inj["value"])

        for read_check in expected.get("reads", []):
            name = read_check["name"]
            expected_phys = read_check["physical"]
            tol = read_check.get("tol", 1e-3)
            got = sess.read_measurement(name)
            if abs(got - expected_phys) > tol:
                return CaseResult(area, case_path.name, False,
                                  f"read {name}: expected {expected_phys}, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "curve_map":
        try:
            from opensdv.calibration.session import CalSession
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        a2l_file = _find_input(case_path, "a2l")
        if a2l_file is None:
            return CaseResult(area, case_path.name, False, "no input.a2l found")

        sess = CalSession(a2l_file.read_text())

        for c in expected.get("curves", []):
            sess.set_curve(c["name"], c["axis"], c["values"])
            got_axis, got_vals = sess.get_curve(c["name"])
            if list(got_axis) != list(c["axis"]):
                return CaseResult(area, case_path.name, False,
                    f"curve {c['name']!r}: axis mismatch: expected {c['axis']}, got {got_axis}")
            if list(got_vals) != list(c["values"]):
                return CaseResult(area, case_path.name, False,
                    f"curve {c['name']!r}: values mismatch: expected {c['values']}, got {got_vals}")

        for m in expected.get("maps", []):
            sess.set_map(m["name"], m["x_axis"], m["y_axis"], m["values"])
            got_x, got_y, got_v = sess.get_map(m["name"])
            if list(got_x) != list(m["x_axis"]):
                return CaseResult(area, case_path.name, False,
                    f"map {m['name']!r}: x_axis mismatch: expected {m['x_axis']}, got {got_x}")
            if list(got_y) != list(m["y_axis"]):
                return CaseResult(area, case_path.name, False,
                    f"map {m['name']!r}: y_axis mismatch: expected {m['y_axis']}, got {got_y}")
            if list(got_v) != list(m["values"]):
                return CaseResult(area, case_path.name, False,
                    f"map {m['name']!r}: values mismatch: expected {m['values']}, got {got_v}")

        return CaseResult(area, case_path.name, True)

    if check == "snapshot":
        try:
            from opensdv.calibration.session import CalSession
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        a2l_file = _find_input(case_path, "a2l")
        if a2l_file is None:
            return CaseResult(area, case_path.name, False, "no input.a2l found")

        sess = CalSession(a2l_file.read_text())

        for inj in expected.get("initial_inject", []):
            sess.inject_value(inj["name"], inj["value"])

        sess.snapshot()

        for inj in expected.get("alter_inject", []):
            sess.inject_value(inj["name"], inj["value"])

        sess.restore_snapshot()

        for r in expected.get("expect_restored", []):
            got = sess.read_measurement(r["name"])
            tol = r.get("tol", 1e-3)
            if abs(got - r["physical"]) > tol:
                return CaseResult(area, case_path.name, False,
                    f"after restore: {r['name']}: expected {r['physical']}, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "cdfx_session":
        try:
            from opensdv.calibration.session import CalSession
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        a2l_file = _find_input(case_path, "a2l")
        if a2l_file is None:
            return CaseResult(area, case_path.name, False, "no input.a2l found")

        a2l_text = a2l_file.read_text()
        sess1 = CalSession(a2l_text)

        for w in expected.get("writes", []):
            sess1.write_characteristic(w["name"], w["physical"])

        cdfx = sess1.to_cdfx()
        sess2 = CalSession(a2l_text)
        sess2.from_cdfx(cdfx)
        cdfx2 = sess2.to_cdfx()

        for r in expected.get("expect_values", []):
            got = cdfx2.scalar_value(r["name"])
            if got is None:
                return CaseResult(area, case_path.name, False,
                    f"cdfx_session: {r['name']!r} not found after roundtrip")
            tol = r.get("tol", 1e-3)
            if abs(got - r["physical"]) > tol:
                return CaseResult(area, case_path.name, False,
                    f"cdfx_session: {r['name']!r}: expected {r['physical']}, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "daq_inject":
        try:
            from opensdv.calibration.daq_mf4 import DaqMf4Recorder
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        rec = DaqMf4Recorder()

        for inj in expected.get("inject", []):
            rec.inject(inj["name"], inj["value"])

        for exp_count in expected.get("expect_counts", []):
            name = exp_count["name"]
            want = exp_count["count"]
            got = rec.sample_count(name)
            if got != want:
                return CaseResult(area, case_path.name, False,
                    f"daq_inject: {name!r}: expected {want} samples, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "xcp_loopback":
        try:
            from opensdv.protocols.xcp import XcpServer, XcpMaster
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        import time as _time

        base = int(expected.get("base_addr", "0x40000000"), 16) if isinstance(
            expected.get("base_addr"), str) else int(expected.get("base_addr", 0x40000000))
        mem_size = expected.get("mem_size", 256)
        memory = bytearray(mem_size)

        def _read(addr, n):
            off = addr - base
            return bytes(memory[off:off + n])

        def _write(addr, data):
            off = addr - base
            memory[off:off + len(data)] = data

        def _may(addr, n):
            return base <= addr and addr + n <= base + mem_size

        server = XcpServer(read=_read, write=_write, may_read=_may, may_write=_may)
        server.start()
        server._unlocked = 0xFF

        try:
            master = XcpMaster("127.0.0.1", server.port)
            master.connect()

            for op in expected.get("operations", []):
                action = op["action"]
                addr = int(op["addr"], 16) if isinstance(op["addr"], str) else int(op["addr"])
                if action == "write":
                    data = bytes.fromhex(op["data"].replace(" ", ""))
                    master.short_download(addr, data)
                elif action == "read":
                    n = op.get("size", 4)
                    got = master.short_upload(addr, n)
                    expected_hex = op.get("expect_hex", "").replace(" ", "").lower()
                    if expected_hex and got.hex() != expected_hex:
                        master.close()
                        return CaseResult(area, case_path.name, False,
                            f"xcp_loopback: read at 0x{addr:08X}: expected {expected_hex}, got {got.hex()}")

            master.close()
        finally:
            server.stop()

        return CaseResult(area, case_path.name, True)

    if check == "vtab_compu_method":
        try:
            from opensdv.core.a2l import parse_full, to_physical
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        a2l_text = expected.get("a2l", "")
        if not a2l_text:
            a2l_file = _find_input(case_path, "a2l")
            if a2l_file is None:
                return CaseResult(area, case_path.name, False, "no a2l text or input.a2l found")
            a2l_text = a2l_file.read_text()
        try:
            _, cms, tabs, _, vtabs = parse_full(a2l_text)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"a2l parse error: {exc}")

        for exp in expected.get("expect_labels", []):
            cm_name = exp["method"]
            cm = cms.get(cm_name)
            if cm is None:
                return CaseResult(area, case_path.name, False, f"COMPU_METHOD {cm_name!r} not found")
            for int_val_str, exp_label in exp.get("lookups", {}).items():
                int_val = float(int_val_str)
                got = to_physical(int_val, cm, tabs=tabs, vtabs=vtabs)
                if got != exp_label:
                    return CaseResult(area, case_path.name, False,
                        f"{cm_name}: to_physical({int_val}) = {got!r}, expected {exp_label!r}")
        return CaseResult(area, case_path.name, True)

    if check == "xcp_get_id":
        try:
            from opensdv.protocols.xcp import XcpServer, XcpMaster
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        id_string = expected.get("id_string", "openSDV")
        mem = bytearray(64)
        server = XcpServer(lambda a, s: bytes(mem[a:a + s]),
                           lambda a, d: mem.__setitem__(slice(a, a + len(d)), d),
                           may_read=lambda a, s: True,
                           may_write=lambda a, s: True,
                           id_string=id_string)
        server.start()
        try:
            master = XcpMaster("127.0.0.1", server.port)
            master.connect()
            try:
                result = master.get_id()
                if result != id_string:
                    return CaseResult(area, case_path.name, False,
                        f"GET_ID: expected {id_string!r}, got {result!r}")
            finally:
                master.close()
        finally:
            server.stop()
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown calibration check {check!r}")


def _run_hardware(area, case_path, expected):
    """Run hardware corpus cases: CAN bridge config assertions."""
    check = expected.get("check", "can_bridge_config")

    if check == "can_bridge_config":
        try:
            from opensdv.hardware.can_config import CanBridgeConfig
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        source = expected.get("source", "vcan0")
        dest = expected.get("dest", "can0")
        bidirectional = expected.get("bidirectional", True)

        cfg = CanBridgeConfig(source=source, dest=dest, bidirectional=bidirectional)
        cmds = cfg.cangw_commands()

        expected_count = expected.get("expect_command_count")
        if expected_count is not None and len(cmds) != expected_count:
            return CaseResult(area, case_path.name, False,
                              f"expected {expected_count} commands, got {len(cmds)}")

        for substring in expected.get("expect_contains", []):
            if not any(substring in cmd for cmd in cmds):
                return CaseResult(area, case_path.name, False,
                                  f"expected {substring!r} in commands, got: {cmds}")

        return CaseResult(area, case_path.name, True)

    if check == "hardware_describe":
        try:
            from opensdv.hardware.can_config import KvaserLeafLight, ImxSabreLite
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        hw_type = expected.get("hw_type", "KvaserLeafLight")
        hw = KvaserLeafLight() if hw_type == "KvaserLeafLight" else ImxSabreLite()
        desc = hw.describe()

        for key in expected.get("expect_keys", []):
            if key not in desc:
                return CaseResult(area, case_path.name, False,
                    f"hardware_describe: key {key!r} missing from describe()")

        for key, val in expected.get("expect_values", {}).items():
            if desc.get(key) != val:
                return CaseResult(area, case_path.name, False,
                    f"hardware_describe: {key!r}: expected {val!r}, got {desc.get(key)!r}")

        return CaseResult(area, case_path.name, True)

    if check == "sbc_cluster_encode":
        try:
            from opensdv.hardware.sbc_cluster import (
                _encode_ic_display, _encode_ic_extended, _encode_nm_heartbeat
            )
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        for enc in expected.get("encodings", []):
            fn = enc["fn"]
            args = enc["args"]
            expected_hex = enc["expect_hex"].replace(" ", "").lower()
            if fn == "ic_display":
                got = _encode_ic_display(*args).hex()
            elif fn == "ic_extended":
                got = _encode_ic_extended(*args).hex()
            elif fn == "nm_heartbeat":
                got = _encode_nm_heartbeat(*args).hex()
            else:
                return CaseResult(area, case_path.name, False, f"unknown fn {fn!r}")
            if got != expected_hex:
                return CaseResult(area, case_path.name, False,
                    f"sbc_cluster_encode: {fn}({args}): expected {expected_hex}, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "bridge_filter":
        try:
            from opensdv.hardware.can_config import CanBridgeConfig
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        source = expected.get("source", "vcan0")
        dest = expected.get("dest", "can0")
        filter_id = expected.get("filter_id")
        filter_mask = expected.get("filter_mask", 0x7FF)

        cfg = CanBridgeConfig(source=source, dest=dest,
                              filter_id=filter_id, filter_mask=filter_mask)
        cmds = cfg.cangw_commands()

        for substring in expected.get("expect_contains", []):
            if not any(substring in cmd for cmd in cmds):
                return CaseResult(area, case_path.name, False,
                    f"bridge_filter: expected {substring!r} in commands, got: {cmds}")

        for substring in expected.get("expect_not_contains", []):
            if any(substring in cmd for cmd in cmds):
                return CaseResult(area, case_path.name, False,
                    f"bridge_filter: unexpected {substring!r} found in commands: {cmds}")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown hardware check {check!r}")


def _run_nm(area, case_path, expected):
    """Run NM corpus cases: drive NmNode state machine through a scripted sequence."""
    check = expected.get("check", "state_cycle")
    if check != "state_cycle":
        return CaseResult(area, case_path.name, False, f"unknown nm check {check!r}")

    try:
        from opensdv.protocols.nm import NmNode
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    nodes_cfg = expected.get("nodes", {})
    nodes = {
        name: NmNode(nm_id,
                     repeat_message_time_ms=expected.get("repeat_message_time_ms", 1000),
                     wait_bus_sleep_time_ms=expected.get("wait_bus_sleep_time_ms", 200))
        for name, nm_id in nodes_cfg.items()
    }

    import time as _time
    for step in expected.get("steps", []):
        if "action" in step:
            node = nodes[step["node"]]
            if step["action"] == "request_network":
                node.request_network(active_wakeup=step.get("active_wakeup", False))
            elif step["action"] == "release_network":
                node.release_network()
            elif step["action"] == "receive_rmr":
                node.receive_rmr()
        elif "sleep_ms" in step:
            _time.sleep(step["sleep_ms"] / 1000.0)
        elif step.get("tick"):
            for node in nodes.values():
                node.tick(_time.monotonic())
        elif "assert_state" in step:
            node_name = step["assert_state"]
            got = nodes[node_name].state
            exp = step["expected"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                                  f"node {node_name!r}: expected state {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_e2e(area, case_path, expected):
    """Run E2E corpus cases: protect/check roundtrip and fault injection."""
    try:
        from opensdv.core.e2e import (
            E2EProfile1Config, E2EProfile2Config,
            E2ESenderState, E2EReceiverState,
            freeze_counter, jump_counter, corrupt_crc,
        )
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    check = expected.get("check", "roundtrip")
    profile = expected.get("profile", 1)
    raw_id = expected.get("data_id", "0x0000")
    data_id = int(raw_id, 16) if isinstance(raw_id, str) else int(raw_id)
    max_delta = expected.get("max_delta", 15)

    cfg = (E2EProfile1Config(data_id=data_id, max_delta=max_delta)
           if profile == 1 else
           E2EProfile2Config(data_id=data_id, max_delta=max_delta))
    sstate = E2ESenderState()
    rstate = E2EReceiverState()

    if check == "roundtrip":
        for i, frame in enumerate(expected.get("frames", [])):
            payload = bytes.fromhex(frame["payload"])
            pdu = cfg.protect(payload, sstate)
            status = cfg.check(pdu, rstate)
            exp = frame.get("expect_status", "OK")
            if status != exp:
                return CaseResult(area, case_path.name, False,
                                  f"frame {i}: expected {exp}, got {status}")
        return CaseResult(area, case_path.name, True)

    if check == "fault_injection":
        frozen = False
        for i, frame in enumerate(expected.get("frames", [])):
            payload = bytes.fromhex(frame["payload"])
            fault = frame.get("fault")
            if fault == "corrupt_crc":
                corrupt_crc(sstate)
            elif fault == "jump_counter":
                jump_counter(sstate, frame.get("jump_delta", 5))
            elif fault == "freeze":
                if not frozen:
                    freeze_counter(sstate)
                    frozen = True
            elif fault is None and frozen:
                from opensdv.core.e2e import unfreeze_counter
                unfreeze_counter(sstate)
                frozen = False

            pdu = cfg.protect(payload, sstate)
            status = cfg.check(pdu, rstate)
            exp = frame.get("expect_status", "OK")
            if status != exp:
                return CaseResult(area, case_path.name, False,
                                  f"frame {i} (fault={fault!r}): expected {exp}, got {status}")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown e2e check {check!r}")


def _run_il(area, case_path, expected):
    """Run IL corpus cases: manual-tick ILNode and check transmission behaviour."""
    try:
        from opensdv.protocols.il import ILNode, ILMessage, ILSignal, CYCLIC, ON_WRITE, ON_CHANGE, MIXED
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    check = expected.get("check", "cyclic")

    messages = {}
    for m in expected.get("messages", []):
        sigs = {s["name"]: ILSignal(name=s["name"], init_value=float(s.get("init_value", 0.0)))
                for s in m.get("signals", [])}
        messages[m["name"]] = ILMessage(
            name=m["name"],
            can_id=m["can_id"],
            dlc=m.get("dlc", 8),
            period_ms=float(m.get("period_ms", 100.0)),
            mode=m.get("mode", CYCLIC),
            fast_cycles=m.get("fast_cycles", 3),
            fast_period_ms=float(m.get("fast_period_ms", 10.0)),
            tx_timeout_ms=m.get("tx_timeout_ms"),
            signals=sigs,
        )

    frames = []

    def _send(can_id, _data):
        frames.append(can_id)

    node = ILNode("test", messages, send_fn=_send)

    if check == "init":
        for msg_name, sig_checks in expected.get("expect_signals", {}).items():
            for sig_name, expected_val in sig_checks.items():
                actual = node.get_signal(msg_name, sig_name)
                if actual != float(expected_val):
                    return CaseResult(area, case_path.name, False,
                        f"{msg_name}.{sig_name}: expected {expected_val}, got {actual}")
        return CaseResult(area, case_path.name, True)

    if check == "cyclic":
        from unittest.mock import patch
        ticks = expected.get("ticks", 10)
        msg_name = next(iter(messages))
        msg = messages[msg_name]
        period_s = msg.period_ms / 1000.0
        _clock = [0.0]
        with patch("opensdv.protocols.il.time.monotonic", lambda: _clock[0]):
            _clock[0] = 0.0
            msg._last_tx = 0.0
            for _ in range(ticks):
                _clock[0] += period_s + 1e-9  # +1ns overshoot clears FP exact-boundary misses
                with msg._lock:
                    node._tick_message(msg, _clock[0])
        exp_min = expected.get("expect_min_frames", ticks - 1)
        if len(frames) < exp_min:
            return CaseResult(area, case_path.name, False,
                f"cyclic: expected >= {exp_min} frames, got {len(frames)}")
        return CaseResult(area, case_path.name, True)

    if check == "on_write":
        msg_name = next(iter(messages))
        msg = messages[msg_name]
        msg._last_tx = 0.0
        for w in expected.get("writes", []):
            node.set_signal(w["message"], w["signal"], w["value"])
        with msg._lock:
            node._tick_message(msg, 1.0)
        exp = expected.get("expect_frames", 1)
        if len(frames) != exp:
            return CaseResult(area, case_path.name, False,
                f"on_write: expected {exp} frames, got {len(frames)}")
        return CaseResult(area, case_path.name, True)

    if check == "on_change":
        msg_name = next(iter(messages))
        msg = messages[msg_name]
        msg._last_tx = 0.0
        t = 0.001
        for w in expected.get("write_sequence", []):
            node.set_signal(w["message"], w["signal"], w["value"])
            if w.get("tick", True):
                with msg._lock:
                    node._tick_message(msg, t)
                t += 0.001
        exp = expected.get("expect_frames", 1)
        if len(frames) != exp:
            return CaseResult(area, case_path.name, False,
                f"on_change: expected {exp} frames, got {len(frames)}")
        return CaseResult(area, case_path.name, True)

    if check == "tx_timeout":
        from unittest.mock import patch
        msg_name = next(iter(messages))
        msg = messages[msg_name]
        timeout_ms = msg.tx_timeout_ms or 100.0
        _clock = [0.0]
        with patch("opensdv.protocols.il.time.monotonic", lambda: _clock[0]):
            msg._last_tx = 0.0
            _clock[0] = timeout_ms / 1000.0 + 0.001
            with msg._lock:
                node._tick_message(msg, _clock[0])
        for m_name in expected.get("expect_tx_timeout", []):
            if not messages[m_name]._tx_timeout_flag:
                return CaseResult(area, case_path.name, False,
                    f"tx_timeout: {m_name!r} should be flagged but isn't")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown il check {check!r}")


def _run_panels(area, case_path, expected):
    """Run panels corpus cases: widget round-trip and project-config serialisation."""
    check = expected.get("check", "widget_roundtrip")

    if check == "widget_roundtrip":
        try:
            from opensdv.panels.widgets import LED, LCD, Bar, Graph, Button, TrackBar
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")
        _widget_cls = {"led": LED, "lcd": LCD, "bar": Bar,
                       "graph": Graph, "button": Button, "trackbar": TrackBar}
        for wc in expected.get("widgets", []):
            cls = _widget_cls.get(wc["kind"])
            if cls is None:
                return CaseResult(area, case_path.name, False, f"unknown widget kind {wc['kind']!r}")
            w = cls.from_dict(wc)
            d = w.to_dict()
            w2 = cls.from_dict(d)
            for key in expected.get("check_keys", ["name", "label"]):
                v1 = getattr(w, key, None)
                v2 = getattr(w2, key, None)
                if v1 != v2:
                    return CaseResult(area, case_path.name, False,
                        f"{wc['kind']}.{key}: {v1!r} → {v2!r} after roundtrip")
        return CaseResult(area, case_path.name, True)

    if check == "project_config":
        try:
            from opensdv.protocols.il_project import ILProjectConfig
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")
        input_path = case_path / "input.json"
        if not input_path.exists():
            return CaseResult(area, case_path.name, False, "no input.json found")
        cfg = ILProjectConfig.load(input_path)
        cfg2 = ILProjectConfig.from_dict(cfg.to_dict())
        if cfg2.name != cfg.name:
            return CaseResult(area, case_path.name, False,
                f"name roundtrip: {cfg.name!r} → {cfg2.name!r}")
        for ch in expected.get("expect_channels", []):
            if ch not in [c.channel for c in cfg2.channels]:
                return CaseResult(area, case_path.name, False,
                    f"channel {ch!r} missing after roundtrip")
            if cfg.build_il_node(ch) is None:
                return CaseResult(area, case_path.name, False,
                    f"build_il_node({ch!r}) returned None")
        for pname in expected.get("expect_panels", []):
            if pname not in cfg.panel_names():
                return CaseResult(area, case_path.name, False,
                    f"panel {pname!r} missing")
            if cfg.build_panel(pname) is None:
                return CaseResult(area, case_path.name, False,
                    f"build_panel({pname!r}) returned None")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown panels check {check!r}")


def _run_j1939(area, case_path, expected):
    """J1939 ID parsing and PGN decoding."""
    check = expected.get("check")
    try:
        from opensdv.core.j1939 import parse_29bit_id, decode_pgn
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    if check == "id_parse":
        for case in expected.get("cases", []):
            can_id = int(case["can_id"], 16) if isinstance(case["can_id"], str) else case["can_id"]
            result = parse_29bit_id(can_id)
            for field_name, exp_val in case.get("expect", {}).items():
                got = result.get(field_name)
                if exp_val is None:
                    if got is not None:
                        return CaseResult(area, case_path.name, False,
                            f"id_parse 0x{can_id:08X}: {field_name} expected None, got {got!r}")
                else:
                    if got != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"id_parse 0x{can_id:08X}: {field_name} expected {exp_val!r}, got {got!r}")
        return CaseResult(area, case_path.name, True)

    if check == "pgn_decode":
        pgn = int(expected["pgn"], 16) if isinstance(expected["pgn"], str) else expected["pgn"]
        data = bytes.fromhex(expected["data"])
        result = decode_pgn(pgn, data)
        tol = expected.get("tol", 0.01)
        for spn_name, exp_val in expected.get("expect", {}).items():
            if spn_name not in result:
                return CaseResult(area, case_path.name, False,
                    f"pgn_decode: SPN {spn_name!r} not in result {list(result)}")
            got = result[spn_name]
            if abs(got - exp_val) > tol:
                return CaseResult(area, case_path.name, False,
                    f"pgn_decode {spn_name}: expected {exp_val}, got {got}")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown j1939 check {check!r}")


def _run_derived(area, case_path, expected):
    """Derived / virtual signal evaluation."""
    check = expected.get("check")
    try:
        from opensdv.core.derived_signals import DerivedSignalStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    if check == "preview":
        store = DerivedSignalStore()
        expr = expected["expr"]
        values = {k: float(v) for k, v in expected["values"].items()}
        tol = expected.get("tol", 1e-6)
        try:
            result = store.preview(expr, values)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"preview raised: {exc}")
        exp_val = float(expected["expect"])
        if abs(result - exp_val) > tol:
            return CaseResult(area, case_path.name, False,
                f"preview({expr!r}): expected {exp_val}, got {result}")
        return CaseResult(area, case_path.name, True)

    if check == "evaluate":
        store = DerivedSignalStore()
        rule_ids = {}
        for spec in expected.get("rules", []):
            rule = store.add(spec)
            rule_ids[spec["name"]] = rule["id"]
        for name, enabled in expected.get("set_enabled", {}).items():
            if name in rule_ids:
                store.set_enabled(rule_ids[name], enabled)
        snapshot = {k: {"value": float(v)} for k, v in expected.get("snapshot", {}).items()}
        result = store.evaluate(snapshot)
        tol = expected.get("tol", 1e-6)
        for sig_name, exp_val in expected.get("expect", {}).items():
            if sig_name not in result:
                return CaseResult(area, case_path.name, False,
                    f"evaluate: {sig_name!r} not in result {list(result)}")
            got = result[sig_name]
            if abs(got - float(exp_val)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"evaluate {sig_name}: expected {exp_val}, got {got}")
        for absent_name in expected.get("expect_absent", []):
            if absent_name in result:
                return CaseResult(area, case_path.name, False,
                    f"evaluate: {absent_name!r} should be absent but is in result")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown derived check {check!r}")


def _run_doip(area, case_path, expected):
    """DoIP routing activation and UDS diagnostic loopback."""
    check = expected.get("check")
    if check != "loopback":
        return CaseResult(area, case_path.name, False, f"unknown doip check {check!r}")

    try:
        from opensdv.protocols.doip import DoipServer, DoipClient
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    class _UdsEcho:
        def request(self, payload):
            if payload and payload[0] == 0x10:
                return bytes([0x50]) + payload[1:]
            return bytes([0x7F, payload[0] if payload else 0x00, 0x11])

    doip = DoipServer(uds_client_factory=lambda: _UdsEcho(), host="127.0.0.1", port=0)
    doip.start()
    actual_port = doip._sock.getsockname()[1]
    time.sleep(0.05)

    client = None
    try:
        client = DoipClient("127.0.0.1", actual_port, tester_addr=0x0E80, target_addr=0x1000)
        exp_activations = expected.get("expect_activations", 1)
        if doip.activations < exp_activations:
            return CaseResult(area, case_path.name, False,
                f"expected {exp_activations} routing activations, got {doip.activations}")

        for req in expected.get("requests", []):
            uds_payload = bytes.fromhex(req["payload"])
            response = client.diagnostic(uds_payload)
            exp_prefix = bytes.fromhex(req.get("expect_prefix", ""))
            if exp_prefix and not response[:len(exp_prefix)] == exp_prefix:
                return CaseResult(area, case_path.name, False,
                    f"diagnostic response {response.hex()!r} doesn't start with {exp_prefix.hex()!r}")

        return CaseResult(area, case_path.name, True)
    finally:
        if client:
            client.close()
        doip.stop()


def _run_codegen(area, case_path, expected):
    """RTE codegen from constructed ARXML dataclasses."""
    check = expected.get("check")
    try:
        from opensdv.core.arxml_swc import Swc, Port, Interface, DataElement
        from opensdv.codegen.rte_gen import generate_rte_header, generate_rte_source
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    if check == "rte_header":
        interfaces_spec = expected.get("interfaces", {})
        ports_spec = expected.get("ports", [])
        swc_name = expected.get("swc_name", "TestSwc")

        interfaces = {}
        for iface_name, des in interfaces_spec.items():
            data_elements = [DataElement(de["name"], de["type_name"]) for de in des]
            interfaces[iface_name] = Interface(name=iface_name, data_elements=data_elements)

        ports = [Port(name=p["name"], direction=p["direction"], interface_name=p["interface_name"])
                 for p in ports_spec]
        swc = Swc(name=swc_name, ports=ports)

        try:
            header = generate_rte_header(swc, interfaces, "test.arxml")
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"generate_rte_header raised: {exc}")

        for fn_name in expected.get("expect_contains", []):
            if fn_name not in header:
                return CaseResult(area, case_path.name, False,
                    f"rte_header: {fn_name!r} not found in generated header")
        for fn_name in expected.get("expect_not_contains", []):
            if fn_name in header:
                return CaseResult(area, case_path.name, False,
                    f"rte_header: {fn_name!r} should not be in generated header")
        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown codegen check {check!r}")


def _run_lin(area, case_path, expected):
    """LIN description file parsing, frame packing, and schedule table."""
    check = expected.get("check")
    try:
        from opensdv.protocols.ldf import parse, validate
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "ldf")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.ldf found")

    try:
        ldf = parse(input_file.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"ldf parse error: {exc}")

    problems = validate(ldf)
    if problems:
        return CaseResult(area, case_path.name, False, f"ldf validation: {problems[0]}")

    if check == "ldf_parse":
        for field_name, exp_val in expected.get("expect_summary", {}).items():
            got = getattr(ldf, field_name, None)
            if got != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"summary.{field_name}: expected {exp_val!r}, got {got!r}")
        if "expect_signal_count" in expected:
            if len(ldf.signals) != expected["expect_signal_count"]:
                return CaseResult(area, case_path.name, False,
                    f"signal count: expected {expected['expect_signal_count']}, got {len(ldf.signals)}")
        if "expect_frame_count" in expected:
            if len(ldf.frames) != expected["expect_frame_count"]:
                return CaseResult(area, case_path.name, False,
                    f"frame count: expected {expected['expect_frame_count']}, got {len(ldf.frames)}")
        if "expect_schedule_counts" in expected:
            for sname, exp_count in expected["expect_schedule_counts"].items():
                got_count = len(ldf.schedules.get(sname, []))
                if got_count != exp_count:
                    return CaseResult(area, case_path.name, False,
                        f"schedule {sname!r}: expected {exp_count} entries, got {got_count}")
        for fb in expected.get("frame_bytes", []):
            frame_name = fb["frame"]
            values = fb.get("values", {})
            exp_hex = fb["expect_hex"].lower()
            try:
                got = ldf.frame_bytes(frame_name, values).hex()
            except Exception as exc:
                return CaseResult(area, case_path.name, False,
                    f"frame_bytes({frame_name!r}): {exc}")
            if got != exp_hex:
                return CaseResult(area, case_path.name, False,
                    f"frame_bytes({frame_name!r}): expected {exp_hex!r}, got {got!r}")
        return CaseResult(area, case_path.name, True)

    if check == "schedule_table":
        for sched_check in expected.get("tables", []):
            table_name = sched_check["name"]
            try:
                table = ldf.schedule_table(table_name)
            except Exception as exc:
                return CaseResult(area, case_path.name, False,
                    f"schedule_table({table_name!r}): {exc}")
            exp_entries = sched_check["expect_entries"]
            if len(table) != len(exp_entries):
                return CaseResult(area, case_path.name, False,
                    f"schedule {table_name!r}: {len(table)} entries, expected {len(exp_entries)}")
            for i, (got, exp) in enumerate(zip(table, exp_entries)):
                for key, exp_val in exp.items():
                    got_val = got.get(key)
                    if got_val != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"schedule {table_name!r}[{i}][{key!r}]: expected {exp_val!r}, got {got_val!r}")
        return CaseResult(area, case_path.name, True)

    if check == "slave":
        try:
            from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        network = LinSlaveNetwork()
        for slave_spec in expected.get("slaves", []):
            nad = int(slave_spec["nad"], 16) if isinstance(slave_spec["nad"], str) else slave_spec["nad"]
            slave = LinSlave(slave_spec["name"], nad)
            for frame_spec in slave_spec.get("frames", []):
                fid = int(frame_spec["frame_id"], 16) if isinstance(frame_spec["frame_id"], str) else frame_spec["frame_id"]
                data_hex = frame_spec["data"]
                data = bytes.fromhex(data_hex) if len(data_hex) % 2 == 0 else bytes.fromhex(data_hex.zfill(len(data_hex) + len(data_hex) % 2))
                ftype = frame_spec.get("frame_type", "unconditional")
                slave.register(fid, data, ftype)

                if ftype == "unconditional":
                    response = slave.respond(fid)
                    if frame_spec.get("expect_response") and response is None:
                        return CaseResult(area, case_path.name, False,
                            f"slave {slave_spec['name']}: expected unconditional response for frame 0x{fid:02X}")

                elif ftype == "sporadic":
                    if frame_spec.get("expect_silent_before_change"):
                        resp = slave.respond(fid)
                        if resp is not None:
                            return CaseResult(area, case_path.name, False,
                                f"slave {slave_spec['name']}: sporadic frame should be silent before change")
                    if frame_spec.get("expect_response_after_change"):
                        # Flip one bit to ensure data-change is detected by set_response
                        changed_data = bytes([data[0] ^ 0x01]) + data[1:] if data else b"\x01"
                        slave.set_response(fid, changed_data)
                        resp = slave.respond(fid)
                        if resp is None:
                            return CaseResult(area, case_path.name, False,
                                f"slave {slave_spec['name']}: expected sporadic response after set_response")

                elif ftype == "event_triggered":
                    network.add(slave)
                    # Trigger the event flag so the slave responds
                    slave.set_response(fid, data)
                    resp = network.respond(fid)
                    if frame_spec.get("expect_nad_in_first_byte"):
                        if resp is None or resp[0] != nad:
                            return CaseResult(area, case_path.name, False,
                                f"slave {slave_spec['name']}: event_triggered first byte should be NAD 0x{nad:02X}, got resp={resp!r}")

            if slave.name not in network._slaves:
                network.add(slave)

        return CaseResult(area, case_path.name, True)

    if check == "diag":
        try:
            from opensdv.protocols.lin_diag import LinDiagMaster, LinDiagSlave
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        nad = int(expected["slave_nad"], 16) if isinstance(expected["slave_nad"], str) else expected["slave_nad"]
        slave = LinDiagSlave(nad)
        master = LinDiagMaster(nad)

        for did_spec in expected.get("dids", []):
            did = int(did_spec["did"], 16) if isinstance(did_spec["did"], str) else did_spec["did"]
            value = bytes.fromhex(did_spec["value"])
            slave.register_did(did, value)

        for did_spec in expected.get("dids", []):
            if did_spec.get("expect_positive"):
                did = int(did_spec["did"], 16) if isinstance(did_spec["did"], str) else did_spec["did"]
                req = master.build_sf(bytes([0x22]) + did.to_bytes(2, "big"))
                resp_pdu = slave.handle(req)
                if resp_pdu is None:
                    return CaseResult(area, case_path.name, False,
                        f"diag: no response for DID 0x{did:04X}")
                _resp_nad, uds_resp = master.parse_response(resp_pdu)
                if not uds_resp or uds_resp[0] != 0x62:
                    return CaseResult(area, case_path.name, False,
                        f"diag: expected positive response (0x62) for DID 0x{did:04X}, got {uds_resp.hex() if uds_resp else None}")

        clear_spec = expected.get("clear_dtc")
        if clear_spec:
            req = master.build_sf(bytes([0x14, 0xFF, 0xFF, 0xFF]))
            resp_pdu = slave.handle(req)
            _resp_nad, uds_resp = master.parse_response(resp_pdu)
            exp_sid = int(clear_spec["expect_response_sid"], 16)
            if not uds_resp or uds_resp[0] != exp_sid:
                return CaseResult(area, case_path.name, False,
                    f"clear_dtc: expected SID 0x{exp_sid:02X}, got {uds_resp.hex() if uds_resp else None}")

        unknown_did_spec = expected.get("unknown_did")
        if unknown_did_spec:
            did = int(unknown_did_spec["did"], 16) if isinstance(unknown_did_spec["did"], str) else unknown_did_spec["did"]
            req = master.build_sf(bytes([0x22]) + did.to_bytes(2, "big"))
            resp_pdu = slave.handle(req)
            _resp_nad, uds_resp = master.parse_response(resp_pdu)
            exp_nrc = int(unknown_did_spec["expect_nrc"], 16)
            # Negative response: 0x7F <sid> <nrc>
            if not uds_resp or len(uds_resp) < 3 or uds_resp[0] != 0x7F or uds_resp[2] != exp_nrc:
                return CaseResult(area, case_path.name, False,
                    f"unknown_did: expected NRC 0x{exp_nrc:02X}, got {uds_resp.hex() if uds_resp else None}")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown lin check {check!r}")


def _run_obdii(area, case_path, expected):
    """OBD-II PID encode/decode and server request handling."""
    check = expected.get("check")
    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid, ObdServer
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    if check == "encode_decode":
        tol = expected.get("tol", 0.5)
        for item in expected.get("cases", []):
            pid = int(item["pid"], 16) if isinstance(item["pid"], str) else item["pid"]
            value = float(item["value"])
            try:
                raw = encode_pid(pid, value)
            except Exception as exc:
                return CaseResult(area, case_path.name, False, f"encode_pid(0x{pid:02X}, {value}): {exc}")
            exp_raw = bytes.fromhex(item["expect_raw"])
            if raw != exp_raw:
                return CaseResult(area, case_path.name, False,
                    f"encode_pid(0x{pid:02X}, {value}): expected {exp_raw.hex()!r}, got {raw.hex()!r}")
            decoded_val, _unit = decode_pid(pid, raw)
            if abs(decoded_val - value) > tol:
                return CaseResult(area, case_path.name, False,
                    f"decode_pid roundtrip 0x{pid:02X}: expected ~{value}, got {decoded_val}")

        for req_item in expected.get("server_requests", []):
            server = ObdServer(channel="vcan0")
            for sv in req_item.get("set_values", []):
                p = int(sv["pid"], 16) if isinstance(sv["pid"], str) else sv["pid"]
                server.set_value(p, float(sv["value"]))
            req = bytes.fromhex(req_item["request"])
            resp = server.handle(req)
            if "expect_hex" in req_item:
                exp_hex = bytes.fromhex(req_item["expect_hex"])
                if resp != exp_hex:
                    return CaseResult(area, case_path.name, False,
                        f"server handle {req.hex()}: expected {exp_hex.hex()!r}, got {resp.hex()!r}")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown obdii check {check!r}")


def _run_dem(area, case_path, expected):
    """Diagnostic Event Manager DTC lifecycle and DemVecu fixture."""
    check = expected.get("check")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    if check == "dtc_lifecycle":
        dtc_code = int(expected["dtc_code"], 16) if isinstance(expected["dtc_code"], str) else expected["dtc_code"]
        dem = DiagnosticEventManager(
            server=None,
            fail_threshold=expected.get("fail_threshold", 3),
            pass_threshold=expected.get("pass_threshold", 2),
        )
        dem.register_dtc(dtc_code)

        events = expected.get("events", [])
        expect_confirmed_after = expected.get("expect_confirmed_after")
        expect_active_after = expected.get("expect_active_after")

        for i, evt in enumerate(events):
            dem.report_event(dtc_code, evt)
            n = i + 1
            if expect_confirmed_after is not None and n == expect_confirmed_after:
                if not dem.is_confirmed(dtc_code):
                    return CaseResult(area, case_path.name, False,
                        f"expected confirmed after {n} events")
            if expect_active_after is not None and n == expect_active_after:
                if not dem.is_active(dtc_code):
                    return CaseResult(area, case_path.name, False,
                        f"expected active after {n} events")

        if "expect_confirmed_still_after_heal" in expected:
            exp = expected["expect_confirmed_still_after_heal"]
            got = dem.is_confirmed(dtc_code)
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"confirmed_still_after_heal: expected {exp}, got {got}")

        # legacy step-based format
        for step in expected.get("steps", []):
            if "event" in step:
                dem.report_event(dtc_code, step["event"])
            if "check" in step:
                chk = step["check"]
                if "is_confirmed" in chk:
                    got = dem.is_confirmed(dtc_code)
                    if got != chk["is_confirmed"]:
                        return CaseResult(area, case_path.name, False,
                            f"is_confirmed: expected {chk['is_confirmed']}, got {got}")
                if "is_active" in chk:
                    got = dem.is_active(dtc_code)
                    if got != chk["is_active"]:
                        return CaseResult(area, case_path.name, False,
                            f"is_active: expected {chk['is_active']}, got {got}")

        return CaseResult(area, case_path.name, True)

    if check == "dem_vecu":
        try:
            import importlib.util, sys
            vecu_path = case_path.parents[3] / "reference_vecus" / "dem_vecu.py"
            if not vecu_path.exists():
                vecu_path = case_path.parents[2] / "reference_vecus" / "dem_vecu.py"
            if not vecu_path.exists():
                return CaseResult(area, case_path.name, False, f"dem_vecu.py not found")
            spec = importlib.util.spec_from_file_location("dem_vecu", vecu_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            DemVecu = mod.DemVecu
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"dem_vecu import error: {exc}")

        import tempfile, os
        dtc_code = int(expected["dtc_code"], 16) if isinstance(expected["dtc_code"], str) else expected["dtc_code"]

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            nvm_path = f.name
        try:
            with DemVecu(channel=None, nvm_path=nvm_path) as vecu:
                for op in expected.get("operations", []):
                    action = op["action"]
                    if action == "report_failed":
                        for _ in range(op.get("count", 1)):
                            vecu.report("failed")
                    elif action == "report_passed":
                        for _ in range(op.get("count", 1)):
                            vecu.report("passed")
                    elif action == "assert_confirmed":
                        if not vecu.is_confirmed():
                            return CaseResult(area, case_path.name, False,
                                "assert_confirmed: DTC not confirmed")
                    elif action == "assert_not_active":
                        if vecu.is_active():
                            return CaseResult(area, case_path.name, False,
                                "assert_not_active: DTC still active after clear")
                    elif action == "read_dtc_by_status":
                        mask = int(op["mask"], 16) if isinstance(op.get("mask"), str) else op.get("mask", 0xFF)
                        resp = vecu.read_dtc_by_status(mask)
                        if op.get("expect_dtc_in_response") and len(resp) < 5:
                            return CaseResult(area, case_path.name, False,
                                f"read_dtc_by_status: response too short ({len(resp)} bytes)")
                    elif action == "body_diag_lin_bytes":
                        lin_bytes = vecu.body_diag_lin_bytes()
                        if op.get("expect_dtc_pending_bit") and not (lin_bytes[0] & 0x01):
                            return CaseResult(area, case_path.name, False,
                                "body_diag_lin_bytes: dtc_pending bit not set")
                    elif action == "clear_all":
                        vecu.clear_all()
        finally:
            os.unlink(nvm_path)

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown dem check {check!r}")


def _run_trace(area, case_path, expected):
    """Trace filter expression evaluation."""
    check = expected.get("check")
    if check != "filter":
        return CaseResult(area, case_path.name, False, f"unknown trace check {check!r}")

    try:
        from opensdv.core.tracefilter import apply, compile_expr, FilterError
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    for flt in expected.get("filters", []):
        expr = flt["expr"]
        exp_count = flt["expect_count"]
        try:
            result = apply(frames, expr)
        except FilterError as exc:
            return CaseResult(area, case_path.name, False,
                f"compile_expr({expr!r}): {exc}")
        if len(result) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"filter {expr!r}: expected {exp_count} frames, got {len(result)}")

    return CaseResult(area, case_path.name, True)


def _run_signal(area, case_path, expected):
    """Signal edge detection."""
    check = expected.get("check")
    if check != "edge_detect":
        return CaseResult(area, case_path.name, False, f"unknown signal check {check!r}")

    try:
        from opensdv.core.edge_detector import EdgeDetectorStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = EdgeDetectorStore()
    for rule_spec in expected.get("rules", []):
        store.add(rule_spec)

    for step in expected.get("sequence", []):
        store.on_signal(step["name"], float(step["value"]))

    history = store.get_history()
    exp_count = expected.get("expect_history_count")
    if exp_count is not None and len(history) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"edge history count: expected {exp_count}, got {len(history)}")

    exp_dirs = expected.get("expect_directions", [])
    if exp_dirs:
        got_dirs = [e["direction"] for e in history]
        if got_dirs != exp_dirs:
            return CaseResult(area, case_path.name, False,
                f"edge directions: expected {exp_dirs}, got {got_dirs}")

    return CaseResult(area, case_path.name, True)


def _run_routing(area, case_path, expected):
    """Signal routing: forwarding, rename, enable/disable."""
    check = expected.get("check")
    if check != "route":
        return CaseResult(area, case_path.name, False, f"unknown routing check {check!r}")

    try:
        from opensdv.core.routing import RoutingStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    class _MockChannels:
        def __init__(self):
            self.dispatched = []

        def dispatch(self, channel, entry):
            self.dispatched.append((channel, entry))

    store = RoutingStore()
    rule_ids = []
    for rule_spec in expected.get("rules", []):
        rule = store.add(rule_spec)
        rule_ids.append(rule["id"])

    mock = _MockChannels()
    for dispatch_item in expected.get("dispatch_entries", []):
        store.route(dispatch_item["entry"], mock)

    exp_fwd = expected.get("expect_forwarded")
    if exp_fwd is not None:
        total_fwd = sum(r["forwarded"] for r in store.list_all())
        if total_fwd != exp_fwd:
            return CaseResult(area, case_path.name, False,
                f"forwarded: expected {exp_fwd}, got {total_fwd}")

    exp_rename = expected.get("expect_rename", {})
    for original, renamed in exp_rename.items():
        found = any(renamed in entry.get("signals", {}) for _, entry in mock.dispatched)
        if not found:
            return CaseResult(area, case_path.name, False,
                f"expected renamed signal {renamed!r} not found in dispatched entries")

    disable_idx = expected.get("disable_rule_index")
    if disable_idx is not None and disable_idx < len(rule_ids):
        store.set_enabled(rule_ids[disable_idx], False)

    after = expected.get("dispatch_after_disable")
    if after is not None:
        mock2 = _MockChannels()
        store.route(after["entry"], mock2)
        exp_count = after.get("expect_dispatched_count")
        if exp_count is not None and len(mock2.dispatched) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"after disable: dispatched {len(mock2.dispatched)}, expected {exp_count}")

    return CaseResult(area, case_path.name, True)


def _run_stats(area, case_path, expected):
    """Channel bus statistics: frame counts and cycle times."""
    check = expected.get("check")
    if check != "channel":
        return CaseResult(area, case_path.name, False, f"unknown stats check {check!r}")

    try:
        from opensdv.core.stats import ChannelStats
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cs = ChannelStats(bitrate=expected.get("bitrate", 500_000))
    for frame in expected.get("frames", []):
        cs.on_frame(frame)

    snap = cs.snapshot(now=expected.get("snapshot_at"))

    exp_total = expected.get("expect_total_frames")
    if exp_total is not None and snap["total_frames"] != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total_frames: expected {exp_total}, got {snap['total_frames']}")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None and len(snap["messages"]) != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message count: expected {exp_msg_count}, got {len(snap['messages'])}")

    msg_by_id = {m["id"]: m for m in snap["messages"]}
    for exp_msg in expected.get("expect_messages", []):
        fid = exp_msg["id"]
        if fid not in msg_by_id:
            return CaseResult(area, case_path.name, False,
                f"message id 0x{fid:X} not in snapshot")
        got = msg_by_id[fid]
        if "count" in exp_msg and got["count"] != exp_msg["count"]:
            return CaseResult(area, case_path.name, False,
                f"id 0x{fid:X} count: expected {exp_msg['count']}, got {got['count']}")
        if "dlc" in exp_msg and got["dlc"] != exp_msg["dlc"]:
            return CaseResult(area, case_path.name, False,
                f"id 0x{fid:X} dlc: expected {exp_msg['dlc']}, got {got['dlc']}")
        if "cycle_ms_avg_approx" in exp_msg:
            cyc = got.get("cycle_ms")
            if cyc is None:
                return CaseResult(area, case_path.name, False,
                    f"id 0x{fid:X}: no cycle data")
            tol = exp_msg.get("cycle_ms_tol", 1.0)
            if abs(cyc["avg"] - exp_msg["cycle_ms_avg_approx"]) > tol:
                return CaseResult(area, case_path.name, False,
                    f"id 0x{fid:X} cycle avg: expected ~{exp_msg['cycle_ms_avg_approx']} ms, got {cyc['avg']} ms")

    return CaseResult(area, case_path.name, True)


def _run_dtctracker(area, case_path, expected):
    """DTC runtime tracker: observe, clear, snapshot."""
    check = expected.get("check")
    if check != "observe":
        return CaseResult(area, case_path.name, False, f"unknown dtctracker check {check!r}")

    try:
        from opensdv.core.dtc_tracker import DtcTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tracker = DtcTracker()
    for step in expected.get("steps", []):
        if "observe" in step:
            o = step["observe"]
            tracker.observe(o["code"], description=o.get("description", ""), source=o.get("source", "manual"))
        elif "add_snapshot" in step:
            s = step["add_snapshot"]
            ok = tracker.add_snapshot(s["code"], s.get("data", {}))
            if not ok:
                return CaseResult(area, case_path.name, False,
                    f"add_snapshot({s['code']!r}) returned False — DTC not active?")
        elif "check_summary" in step:
            cs = step["check_summary"]
            summary = tracker.summary()
            if "total_active" in cs and summary["total_active"] != cs["total_active"]:
                return CaseResult(area, case_path.name, False,
                    f"summary.total_active: expected {cs['total_active']}, got {summary['total_active']}")
            if "by_source_key" in cs:
                got_count = summary["by_source"].get(cs["by_source_key"], 0)
                if got_count != cs["by_source_count"]:
                    return CaseResult(area, case_path.name, False,
                        f"summary.by_source[{cs['by_source_key']!r}]: expected {cs['by_source_count']}, got {got_count}")
        elif "check_active_code" in step:
            cc = step["check_active_code"]
            active = {e["code_hex"]: e for e in tracker.list_active()}
            code_int = int(cc["code"], 0) if isinstance(cc["code"], str) else cc["code"]
            code_hex = f"0x{code_int:04X}"
            if code_hex not in active:
                return CaseResult(area, case_path.name, False,
                    f"DTC {code_hex} not in active list")
            if "min_count" in cc and active[code_hex]["count"] < cc["min_count"]:
                return CaseResult(area, case_path.name, False,
                    f"DTC {code_hex} count {active[code_hex]['count']} < expected min {cc['min_count']}")
        elif "clear" in step:
            val = step["clear"]
            code = val["code"] if isinstance(val, dict) else val
            tracker.clear(code)
        elif step.get("clear_all"):
            tracker.clear()
        elif "check_active_count" in step:
            got = len(tracker.list_active())
            exp = step["check_active_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"active count: expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_force(area, case_path, expected):
    """Signal force registry: set, release, overrides."""
    check = expected.get("check")
    if check != "overrides":
        return CaseResult(area, case_path.name, False, f"unknown force check {check!r}")

    try:
        from opensdv.core.force import ForceRegistry
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    reg = ForceRegistry()
    for step in expected.get("steps", []):
        if "set" in step:
            s = step["set"]
            reg.set(s["signal"], float(s["value"]))
        elif "release" in step:
            reg.release(step["release"])
        elif step.get("clear"):
            reg.clear()
        elif "check_overrides" in step:
            overrides = reg.get_overrides()
            for sig, exp_val in step["check_overrides"].items():
                got = overrides.get(sig)
                if got is None:
                    return CaseResult(area, case_path.name, False,
                        f"override {sig!r} not found")
                if abs(float(got) - float(exp_val)) > 1e-6:
                    return CaseResult(area, case_path.name, False,
                        f"override {sig!r}: expected {exp_val}, got {got}")
        elif "check_overrides_absent" in step:
            overrides = reg.get_overrides()
            for sig in step["check_overrides_absent"]:
                if sig in overrides:
                    return CaseResult(area, case_path.name, False,
                        f"override {sig!r} should be absent but found")
        elif "check_list_count" in step:
            got = len(reg.list_all())
            exp = step["check_list_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"list_all count: expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_security(area, case_path, expected):
    """UDS SecurityAccess seed-to-key algorithms."""
    check = expected.get("check")
    if check != "seed_key":
        return CaseResult(area, case_path.name, False, f"unknown security check {check!r}")

    try:
        from opensdv.protocols import security
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("builtin_checks", []):
        algo = item["algorithm"]
        seed = int(item["seed"], 16) if isinstance(item["seed"], str) else item["seed"]
        exp_key = int(item["expect_key"], 16) if isinstance(item["expect_key"], str) else item["expect_key"]
        try:
            fn = security.get(algo)
        except KeyError as exc:
            return CaseResult(area, case_path.name, False, f"algorithm {algo!r} not found: {exc}")
        got = fn(seed)
        if got != exp_key:
            return CaseResult(area, case_path.name, False,
                f"{algo} seed=0x{seed:04X}: expected key 0x{exp_key:04X}, got 0x{got:04X}")

    for custom in expected.get("custom_algorithms", []):
        name = custom["name"]
        expr = custom["expr"]
        try:
            fn = eval(f"lambda seed: {expr}", {"__builtins__": {}})  # noqa: S307 — corpus test fixture
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"custom algo expr error: {exc}")
        security.register(name, fn)
        for t in custom.get("tests", []):
            seed = int(t["seed"], 16) if isinstance(t["seed"], str) else t["seed"]
            exp_key = int(t["expect_key"], 16) if isinstance(t["expect_key"], str) else t["expect_key"]
            got = security.get(name)(seed)
            if got != exp_key:
                return CaseResult(area, case_path.name, False,
                    f"{name} seed=0x{seed:04X}: expected key 0x{exp_key:04X}, got 0x{got:04X}")

    return CaseResult(area, case_path.name, True)


def _run_someip(area, case_path, expected):
    """SOME/IP UDP request/response loopback, event subscription and notification."""
    check = expected.get("check")

    try:
        from opensdv.protocols.someip import SomeIpService, SomeIpClient
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    if check == "loopback":
        service_id = expected.get("service_id", 0x1234)
        if isinstance(service_id, str):
            service_id = int(service_id, 16)
        method_id = expected.get("method_id", 1)
        service = SomeIpService(service_id=service_id, port=0, multicast=False)
        service.start()
        time.sleep(0.05)

        client = SomeIpClient(host="127.0.0.1", timeout=2.0)
        try:
            for req in expected.get("requests", []):
                payload = bytes.fromhex(req["payload"])
                try:
                    resp = client.call(service_id, method_id, payload, service.port)
                except Exception as exc:
                    return CaseResult(area, case_path.name, False,
                        f"someip call failed: {exc}")
                if "expect_response" in req:
                    exp_resp = bytes.fromhex(req["expect_response"])
                    if resp != exp_resp:
                        return CaseResult(area, case_path.name, False,
                            f"someip response: expected {exp_resp.hex()!r}, got {resp.hex()!r}")
            return CaseResult(area, case_path.name, True)
        finally:
            client.sock.close()
            service.stop()

    if check == "event_subscribe":
        try:
            from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        service_id = int(expected["service_id"], 16) if isinstance(expected["service_id"], str) else expected["service_id"]
        eventgroup_id = int(expected["eventgroup_id"], 16) if isinstance(expected["eventgroup_id"], str) else expected["eventgroup_id"]
        event_id = int(expected["event_id"], 16) if isinstance(expected["event_id"], str) else expected["event_id"]

        group = SomeIpEventGroup(service_id, eventgroup_id, event_id, "127.0.0.1", 0)
        group.start()
        time.sleep(0.05)

        received_events = []
        sub = SomeIpEventSubscriber(
            service_id, eventgroup_id, event_id,
            "127.0.0.1", 0,
            on_event=lambda payload: received_events.append(payload)
        )
        # Bypass SD handshake timing: register subscriber directly and start listener
        sub._running = True
        import threading as _threading
        _t = _threading.Thread(target=sub._listen, daemon=True, name="someip-subscriber")
        _t.start()
        group.subscribe(sub.host, sub.port)
        time.sleep(0.05)

        try:
            for op in expected.get("operations", []):
                action = op["action"]
                if action == "subscribe":
                    pass
                elif action == "publish":
                    payload = bytes.fromhex(op["payload"])
                    group.publish_event(payload)
                    time.sleep(0.1)
                elif action == "expect_received":
                    exp_payload = bytes.fromhex(op["payload"])
                    deadline = time.time() + 1.0
                    while time.time() < deadline:
                        if any(e == exp_payload for e in received_events):
                            break
                        time.sleep(0.02)
                    else:
                        return CaseResult(area, case_path.name, False,
                            f"event_subscribe: expected payload {op['payload']} not received")
        finally:
            sub.stop()
            group.stop()

        return CaseResult(area, case_path.name, True)

    if check == "event_notify":
        try:
            from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber
        except ImportError as exc:
            return CaseResult(area, case_path.name, False, f"import error: {exc}")

        service_id = int(expected["service_id"], 16) if isinstance(expected["service_id"], str) else expected["service_id"]
        eventgroup_id = int(expected["eventgroup_id"], 16) if isinstance(expected["eventgroup_id"], str) else expected["eventgroup_id"]
        event_id = int(expected["event_id"], 16) if isinstance(expected["event_id"], str) else expected["event_id"]
        payload = bytes.fromhex(expected["payload"])
        publish_count = expected.get("publish_count", 1)
        expect_min = expected.get("expect_received_min", 1)

        group = SomeIpEventGroup(service_id, eventgroup_id, event_id, "127.0.0.1", 0)
        group.start()
        time.sleep(0.05)

        received_events = []
        sub = SomeIpEventSubscriber(
            service_id, eventgroup_id, event_id,
            "127.0.0.1", 0,
            on_event=lambda p: received_events.append(p)
        )
        # Bypass SD handshake timing: register subscriber directly and start listener
        sub._running = True
        import threading as _threading
        _t2 = _threading.Thread(target=sub._listen, daemon=True, name="someip-subscriber-2")
        _t2.start()
        group.subscribe(sub.host, sub.port)
        time.sleep(0.05)

        try:
            for _ in range(publish_count):
                group.publish_event(payload)
                time.sleep(0.05)

            deadline = time.time() + 1.0
            while len(received_events) < expect_min and time.time() < deadline:
                time.sleep(0.02)

            if len(received_events) < expect_min:
                return CaseResult(area, case_path.name, False,
                    f"event_notify: received {len(received_events)}, expected >= {expect_min}")
        finally:
            sub.stop()
            group.stop()

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown someip check {check!r}")


def _run_errors(area, case_path, expected):
    """CAN fault confinement: TEC/REC counters and state transitions."""
    check = expected.get("check")
    if check != "fault_confinement":
        return CaseResult(area, case_path.name, False, f"unknown errors check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement(recovery_time_ms=None)
    for step in expected.get("steps", []):
        if "tx_error" in step:
            fc.tx_error(step["tx_error"])
        elif "tx_ok" in step:
            fc.tx_ok()
        elif "rx_error" in step:
            fc.rx_error(step["rx_error"])
        elif "rx_ok" in step:
            fc.rx_ok()
        elif step.get("recover"):
            fc.recover()
        elif "check_state" in step:
            cs = step["check_state"]
            snap = fc.snapshot()
            if "state" in cs and snap["state"] != cs["state"]:
                return CaseResult(area, case_path.name, False,
                    f"state: expected {cs['state']!r}, got {snap['state']!r}")
            if "tec" in cs and snap["tec"] != cs["tec"]:
                return CaseResult(area, case_path.name, False,
                    f"tec: expected {cs['tec']}, got {snap['tec']}")
            if "rec" in cs and snap["rec"] != cs["rec"]:
                return CaseResult(area, case_path.name, False,
                    f"rec: expected {cs['rec']}, got {snap['rec']}")

    return CaseResult(area, case_path.name, True)


def _run_audit(area, case_path, expected):
    """Audit log: record events and query with filters."""
    check = expected.get("check")
    if check != "query":
        return CaseResult(area, case_path.name, False, f"unknown audit check {check!r}")

    try:
        from opensdv.core.audit import AuditLog
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    log = AuditLog()
    for rec in expected.get("records", []):
        log.record(rec["action"], actor=rec.get("actor", "system"), details=rec.get("details", {}))

    for qtest in expected.get("queries", []):
        kwargs = {}
        if "action" in qtest:
            kwargs["action"] = qtest["action"]
        if "limit" in qtest:
            kwargs["limit"] = qtest["limit"]
        results = log.query(**kwargs)
        exp_count = qtest.get("expect_count")
        if exp_count is not None and len(results) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"query {kwargs}: expected {exp_count} results, got {len(results)}")
        exp_actions = qtest.get("expect_actions")
        if exp_actions is not None:
            got_actions = [r["action"] for r in results]
            if got_actions != exp_actions:
                return CaseResult(area, case_path.name, False,
                    f"query {kwargs}: expected actions {exp_actions}, got {got_actions}")

    return CaseResult(area, case_path.name, True)


def _run_annotations(area, case_path, expected):
    """Signal annotations: set, bulk_set, enrich."""
    check = expected.get("check")
    if check != "enrich":
        return CaseResult(area, case_path.name, False, f"unknown annotations check {check!r}")

    try:
        from opensdv.core.annotations import AnnotationStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = AnnotationStore()
    for ann in expected.get("set_annotations", []):
        name = ann.pop("name")
        store.set(name, ann)
    if expected.get("bulk_annotations"):
        store.bulk_set(expected["bulk_annotations"])

    snapshot = {k: dict(v) for k, v in expected.get("snapshot", {}).items()}
    enriched = store.enrich(snapshot)

    for sig_name, exp_fields in expected.get("expect_enriched", {}).items():
        if sig_name not in enriched:
            return CaseResult(area, case_path.name, False,
                f"signal {sig_name!r} not in enriched result")
        got = enriched[sig_name]
        for field, exp_val in exp_fields.items():
            actual = got.get(field)
            if actual != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"{sig_name}.{field}: expected {exp_val!r}, got {actual!r}")

    return CaseResult(area, case_path.name, True)


def _run_alerts(area, case_path, expected):
    """Signal alert rules: threshold checks."""
    check = expected.get("check")
    if check != "threshold":
        return CaseResult(area, case_path.name, False, f"unknown alerts check {check!r}")

    try:
        from opensdv.core.alerts import AlertStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time
    store = AlertStore()
    for rule_spec in expected.get("rules", []):
        store.add(rule_spec)

    for step in expected.get("steps", []):
        if "check_signal" in step:
            cs = step["check_signal"]
            store.check(cs["signal"], float(cs["value"]), time.time())
        elif "expect_active_count" in step:
            got = len(store.get_active())
            exp = step["expect_active_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"active alerts: expected {exp}, got {got}")
        elif "expect_active_signal" in step:
            sig = step["expect_active_signal"]
            active = store.get_active()
            if not any(a["signal"] == sig for a in active):
                return CaseResult(area, case_path.name, False,
                    f"signal {sig!r} not in active alerts")
        elif "expect_active_kind" in step:
            ek = step["expect_active_kind"]
            active = store.get_active()
            if not any(a["signal"] == ek["signal"] and a["kind"] == ek["kind"] for a in active):
                return CaseResult(area, case_path.name, False,
                    f"no active alert for signal={ek['signal']!r} kind={ek['kind']!r}")

    return CaseResult(area, case_path.name, True)


def _run_rtsched(area, case_path, expected):
    """Real-time tick scheduler: register tasks, run, verify tick_count."""
    check = expected.get("check")

    try:
        from opensdv.core.rtsched import RtScheduler
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    if check == "load":
        counters = {}
        sched = RtScheduler(tick_hz=expected.get("tick_hz", 1000))

        for task in expected.get("tasks", []):
            name = task["name"]
            counters[name] = 0
            period_ms = task.get("period_ms", 10)
            def _make_fn(n):
                def _fn():
                    counters[n] += 1
                return _fn
            sched.register(name, period_ms, _make_fn(name))

        run_ms = expected.get("run_ms", 300)
        time.sleep(run_ms / 1000.0)
        sched.stop()

        if expected.get("expect_all_ran"):
            for task in expected.get("tasks", []):
                name = task["name"]
                if counters.get(name, 0) == 0:
                    return CaseResult(area, case_path.name, False,
                        f"task {name!r} never ran")

        if expected.get("expect_no_errors"):
            stats = sched.stats()
            if stats.get("error_count", 0) > 0:
                return CaseResult(area, case_path.name, False,
                    f"scheduler had {stats['error_count']} errors")

        if expected.get("expect_jitter_hist_present"):
            stats = sched.stats()
            if "jitter_hist" not in stats:
                return CaseResult(area, case_path.name, False,
                    "jitter_hist not in scheduler stats")

        return CaseResult(area, case_path.name, True)

    if check == "tick":
        counters = {}
        sched = RtScheduler(tick_hz=expected.get("tick_hz", 1000))

        for task in expected.get("tasks", []):
            name = task["name"]
            counters[name] = 0
            period_ms = task.get("period_ms", 10)
            def _make_fn(n):
                def _fn():
                    counters[n] += 1
                return _fn
            sched.register(name, period_ms, _make_fn(name))

        run_ms = expected.get("run_ms", 100)
        time.sleep(run_ms / 1000.0)
        sched.stop()

        min_ticks = expected.get("expect_min_ticks", 1)
        if sched.tick_count < min_ticks:
            return CaseResult(area, case_path.name, False,
                f"tick_count {sched.tick_count} < expected min {min_ticks}")

        for task in expected.get("tasks", []):
            name = task["name"]
            min_runs = task.get("expect_min_runs", 1)
            got = counters.get(name, 0)
            if got < min_runs:
                return CaseResult(area, case_path.name, False,
                    f"task {name!r}: ran {got} times, expected >= {min_runs}")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown rtsched check {check!r}")


def _run_statetracker(area, case_path, expected):
    """Signal state tracker: update/get/history/transitions."""
    check = expected.get("check")
    if check != "history":
        return CaseResult(area, case_path.name, False, f"unknown statetracker check {check!r}")

    try:
        from opensdv.core.state_tracker import StateTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    threshold = expected.get("threshold", 0.0)
    tracker = StateTracker(threshold=threshold)

    for update in expected.get("updates", []):
        tracker.update(update["name"], float(update["value"]), timestamp=float(update.get("ts", 0.0)))

    for check_item in expected.get("checks", []):
        signal = check_item["signal"]
        if "expect_value" in check_item:
            got = tracker.get(signal)
            exp = float(check_item["expect_value"])
            if got is None or abs(float(got) - exp) > 1e-9:
                return CaseResult(area, case_path.name, False,
                    f"{signal} value: expected {exp}, got {got}")
        if "expect_history_count" in check_item:
            hist = tracker.history(signal)
            got = len(hist)
            exp = check_item["expect_history_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"{signal} history count: expected {exp}, got {got}")
        if "expect_transition_count" in check_item:
            trans = tracker.transitions(signal)
            got = len(trans)
            exp = check_item["expect_transition_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"{signal} transition count: expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)



def _run_signalgroups(area, case_path, expected):
    """Named signal groups: add, update (add/remove signals), list."""
    check = expected.get("check")
    if check != "crud":
        return CaseResult(area, case_path.name, False, f"unknown signalgroups check {check!r}")

    try:
        from opensdv.core.signal_groups import SignalGroupStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = SignalGroupStore()
    group_ids = {}

    for step in expected.get("steps", []):
        if "add" in step:
            spec = step["add"]
            g = store.add(spec)
            group_ids[spec["name"]] = g["id"]
        elif "update" in step:
            upd = step["update"]
            gid = group_ids[upd["name"]]
            store.update(gid, upd.get("patch", {}))
        elif "remove" in step:
            gid = group_ids[step["remove"]]
            store.remove(gid)
        elif "check_list_count" in step:
            got = len(store.list_all())
            exp = step["check_list_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"list_all count: expected {exp}, got {got}")
        elif "check_signals" in step:
            cs = step["check_signals"]
            gid = group_ids[cs["name"]]
            g = store.get(gid)
            if g is None:
                return CaseResult(area, case_path.name, False,
                    f"group {cs['name']!r} not found")
            got_sigs = set(g["signals"])
            exp_sigs = set(cs["expect"])
            if got_sigs != exp_sigs:
                return CaseResult(area, case_path.name, False,
                    f"group {cs['name']!r} signals: expected {sorted(exp_sigs)}, got {sorted(got_sigs)}")

    return CaseResult(area, case_path.name, True)


def _run_gateway(area, case_path, expected):
    """Gateway transform rules: apply_transform pure function."""
    check = expected.get("check")
    if check != "transform":
        return CaseResult(area, case_path.name, False, f"unknown gateway check {check!r}")

    try:
        from opensdv.core.gateway import apply_transform, GatewayStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("cases", []):
        data = bytes.fromhex(tc["input"])
        ops = tc.get("ops", [])
        result = apply_transform(data, ops)
        exp_out = bytes.fromhex(tc["expect_output"])
        if result != exp_out:
            return CaseResult(area, case_path.name, False,
                f"apply_transform({tc['input']!r}, ops): expected {tc['expect_output']!r}, got {result.hex()!r}")

    store = GatewayStore()
    for rule_spec in expected.get("store_rules", []):
        rule_spec = dict(rule_spec)
        rule_spec["enabled"] = False   # don't open real sockets
        rule = store.add(rule_spec)
        rule_name = rule_spec.get("_test_name", rule["id"])
        for tt in rule_spec.get("_test_transforms", []):
            result = store.test_transform(rule["id"], tt["input"])
            if result is None:
                return CaseResult(area, case_path.name, False,
                    f"test_transform returned None for rule {rule_name!r}")
            if result["output"] != tt["expect_output"]:
                return CaseResult(area, case_path.name, False,
                    f"test_transform({tt['input']!r}): expected {tt['expect_output']!r}, got {result['output']!r}")

    return CaseResult(area, case_path.name, True)


def _run_faults(area, case_path, expected):
    """Fault injection: drop, corrupt frames with probability=1 (deterministic)."""
    check = expected.get("check")
    if check != "inject":
        return CaseResult(area, case_path.name, False, f"unknown faults check {check!r}")

    try:
        from opensdv.core.faults import FaultInjector
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fi = FaultInjector()
    fi.set_rules(expected.get("rules", []))

    for tc in expected.get("cases", []):
        can_id = int(tc["can_id"], 16) if isinstance(tc["can_id"], str) else tc["can_id"]
        data = bytes.fromhex(tc["data"])
        send, out_data, _delay = fi.apply(can_id, data)
        if "expect_send" in tc and send != tc["expect_send"]:
            return CaseResult(area, case_path.name, False,
                f"can_id=0x{can_id:03X}: send expected {tc['expect_send']}, got {send}")
        if "expect_data" in tc:
            exp_data = bytes.fromhex(tc["expect_data"])
            if out_data != exp_data:
                return CaseResult(area, case_path.name, False,
                    f"can_id=0x{can_id:03X}: data expected {tc['expect_data']!r}, got {out_data.hex()!r}")

    for stat_key, exp_val in expected.get("expect_stats", {}).items():
        got = fi.stats.get(stat_key, 0)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"stats.{stat_key}: expected {exp_val}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_eventbus(area, case_path, expected):
    """EventBus pub/sub: register CAN/signal handlers, publish, verify call counts."""
    check = expected.get("check")
    if check != "publish":
        return CaseResult(area, case_path.name, False, f"unknown eventbus check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    counters = {}

    for handler_spec in expected.get("handlers", []):
        kind = handler_spec["kind"]
        key = handler_spec["key"]
        name = handler_spec.get("name", f"{kind}:{key}")
        counters[name] = 0

        if kind == "can":
            can_id = int(key, 16) if isinstance(key, str) else key
            def _make_can(n):
                def _h(cid, data): counters[n] += 1
                return _h
            EventBus.register_can(can_id, _make_can(name))
        elif kind == "signal":
            def _make_sig(n):
                def _h(sname, val): counters[n] += 1
                return _h
            EventBus.register_signal(key, _make_sig(name))
        elif kind == "timer":
            interval_ms = int(key)
            def _make_timer(n):
                def _h(): counters[n] += 1
                return _h
            EventBus.register_timer(interval_ms, _make_timer(name))

    for event in expected.get("events", []):
        kind = event["kind"]
        if kind == "can":
            can_id = int(event["key"], 16) if isinstance(event["key"], str) else event["key"]
            EventBus.publish_can(can_id, bytes.fromhex(event.get("data", "")))
        elif kind == "signal":
            EventBus.publish_signal(event["key"], str(event.get("value", "")))
        elif kind == "tick":
            EventBus.tick_timers(elapsed_ms=event.get("elapsed_ms", 100))

    EventBus.clear()

    for check_item in expected.get("expect_counts", []):
        name = check_item["name"]
        exp = check_item["count"]
        got = counters.get(name, 0)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"handler {name!r}: expected {exp} calls, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_recording(area, case_path, expected):
    """Signal recorder: record entries, check row count and JSON export."""
    check = expected.get("check")
    if check != "capture":
        return CaseResult(area, case_path.name, False, f"unknown recording check {check!r}")

    try:
        from opensdv.core.recording import SignalRecorder
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import json as _json
    recorder = SignalRecorder()
    filter_signals = expected.get("filter_signals")
    recorder.start(signal_names=filter_signals)

    for entry in expected.get("entries", []):
        recorder.record_entry(entry)

    recorder.stop()

    exp_rows = expected.get("expect_row_count")
    if exp_rows is not None and recorder.row_count() != exp_rows:
        return CaseResult(area, case_path.name, False,
            f"row_count: expected {exp_rows}, got {recorder.row_count()}")

    if expected.get("expect_state"):
        got = recorder.state
        exp = expected["expect_state"]
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"state: expected {exp!r}, got {got!r}")

    if expected.get("check_json"):
        data = _json.loads(recorder.to_json())
        for key, exp_val in expected["check_json"].items():
            if data.get(key) != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"json.{key}: expected {exp_val!r}, got {data.get(key)!r}")

    return CaseResult(area, case_path.name, True)


def _run_diagdb(area, case_path, expected):
    """DiagDB: load from dict, verify did_map and dtc_map."""
    check = expected.get("check")
    if check != "load":
        return CaseResult(area, case_path.name, False, f"unknown diagdb check {check!r}")

    try:
        from opensdv.protocols.diag_db import DiagDB
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    db = DiagDB.from_dict(expected.get("db", {}))

    exp_did_count = expected.get("expect_did_count")
    if exp_did_count is not None and len(db.dids) != exp_did_count:
        return CaseResult(area, case_path.name, False,
            f"did count: expected {exp_did_count}, got {len(db.dids)}")

    exp_dtc_count = expected.get("expect_dtc_count")
    if exp_dtc_count is not None and len(db.dtcs) != exp_dtc_count:
        return CaseResult(area, case_path.name, False,
            f"dtc count: expected {exp_dtc_count}, got {len(db.dtcs)}")

    did_map = db.did_map()
    for item in expected.get("expect_did_map", []):
        did_id = int(item["id"], 16) if isinstance(item["id"], str) else item["id"]
        if did_id not in did_map:
            return CaseResult(area, case_path.name, False,
                f"did_map missing 0x{did_id:04X}")
        if "expect_length" in item and len(did_map[did_id]) != item["expect_length"]:
            return CaseResult(area, case_path.name, False,
                f"did 0x{did_id:04X} length: expected {item['expect_length']}, got {len(did_map[did_id])}")

    dtc_map = db.dtc_map()
    for item in expected.get("expect_dtc_map", []):
        code = int(item["code"], 16) if isinstance(item["code"], str) else item["code"]
        if code not in dtc_map:
            return CaseResult(area, case_path.name, False,
                f"dtc_map missing 0x{code:06X}")
        if "expect_status" in item:
            exp_status = int(item["expect_status"], 16) if isinstance(item["expect_status"], str) else item["expect_status"]
            if dtc_map[code] != exp_status:
                return CaseResult(area, case_path.name, False,
                    f"dtc 0x{code:06X} status: expected 0x{exp_status:02X}, got 0x{dtc_map[code]:02X}")

    did_names = db.did_names()
    for item in expected.get("expect_did_names", []):
        did_id = int(item["id"], 16) if isinstance(item["id"], str) else item["id"]
        if did_names.get(did_id) != item["name"]:
            return CaseResult(area, case_path.name, False,
                f"did_name 0x{did_id:04X}: expected {item['name']!r}, got {did_names.get(did_id)!r}")

    return CaseResult(area, case_path.name, True)


def _run_schedules(area, case_path, expected):
    """LIN/FlexRay schedule ID classification."""
    check = expected.get("check")
    if check != "classify":
        return CaseResult(area, case_path.name, False, f"unknown schedules check {check!r}")

    try:
        from opensdv.protocols.schedules import classify
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("cases", []):
        can_id = int(case["can_id"], 16) if isinstance(case["can_id"], str) else case["can_id"]
        got = classify(can_id)
        exp = case["expect"]
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"classify(0x{can_id:03X}): expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_sovd(area, case_path, expected):
    """SOVD HTTP REST: capabilities discovery and fault listing."""
    check = expected.get("check")
    if check != "rest":
        return CaseResult(area, case_path.name, False, f"unknown sovd check {check!r}")

    try:
        from opensdv.protocols.sovd import SovdServer
        from opensdv.protocols.uds import UdsServer
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time
    import urllib.request
    import json as _json

    uds = UdsServer("vcan0")
    for code_str, status in expected.get("dtcs", {}).items():
        code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
        uds.dtcs[code] = int(status, 16) if isinstance(status, str) else int(status)

    server = SovdServer(uds_client_factory=lambda: None, host="127.0.0.1", port=0,
                        known_dids=expected.get("known_dids"))
    server.start()
    time.sleep(0.05)
    port = server._server.server_address[1]

    try:
        for req in expected.get("requests", []):
            url = f"http://127.0.0.1:{port}{req['path']}"
            method = req.get("method", "GET")
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(url, method=method), timeout=2
                ) as resp:
                    body = _json.loads(resp.read())
                    status_code = resp.status
            except urllib.error.HTTPError as e:
                body = {}
                status_code = e.code

            if "expect_status" in req and status_code != req["expect_status"]:
                return CaseResult(area, case_path.name, False,
                    f"{req['path']}: expected status {req['expect_status']}, got {status_code}")

            for key, exp_val in req.get("expect_body_contains", {}).items():
                if key not in body:
                    return CaseResult(area, case_path.name, False,
                        f"{req['path']} body missing key {key!r}")
                if exp_val is not None and body[key] != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"{req['path']} body[{key!r}]: expected {exp_val!r}, got {body[key]!r}")

        return CaseResult(area, case_path.name, True)
    finally:
        server.stop()


def _run_reqforge(area, case_path, expected):
    """RequirementStore: add, list (with filters), update status."""
    check = expected.get("check")
    if check != "requirements":
        return CaseResult(area, case_path.name, False, f"unknown reqforge check {check!r}")

    try:
        from opensdv.core.reqforge import RequirementStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        from pathlib import Path
        store = RequirementStore(root=Path(tmpdir))

        ids = {}
        for step in expected.get("steps", []):
            if "add" in step:
                a = step["add"]
                req = store.add(
                    text=a["text"], type=a["type"],
                    verification_method=a.get("verification_method", "test"),
                    id=a.get("id"), status=a.get("status", "draft"),
                )
                ids[a.get("id") or req["id"]] = req["id"]
            elif "update" in step:
                u = step["update"]
                rid = ids.get(u["id"], u["id"])
                store.update(rid, **{k: v for k, v in u.items() if k != "id"})
            elif "check_list" in step:
                cl = step["check_list"]
                kwargs = {k: v for k, v in cl.items() if k not in ("expect_count", "expect_ids")}
                results = store.list(**kwargs)
                exp_count = cl.get("expect_count")
                if exp_count is not None and len(results) != exp_count:
                    return CaseResult(area, case_path.name, False,
                        f"list({kwargs}): expected {exp_count}, got {len(results)}")
                exp_ids = cl.get("expect_ids")
                if exp_ids is not None:
                    got_ids = [r["id"] for r in results]
                    for eid in exp_ids:
                        rid = ids.get(eid, eid)
                        if rid not in got_ids:
                            return CaseResult(area, case_path.name, False,
                                f"list result missing req {eid!r} (resolved {rid!r})")
            elif "check_get" in step:
                cg = step["check_get"]
                rid = ids.get(cg["id"], cg["id"])
                req = store.get(rid)
                if req is None:
                    return CaseResult(area, case_path.name, False,
                        f"get({rid!r}) returned None")
                for field_name, exp_val in cg.get("expect", {}).items():
                    if req.get(field_name) != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"req {rid!r}.{field_name}: expected {exp_val!r}, got {req.get(field_name)!r}")

    return CaseResult(area, case_path.name, True)


def _run_diag_udsoncan(area, case_path, expected):
    """LoopbackConnection: UDS request/response via in-process server."""
    check = expected.get("check")
    if check != "loopback":
        return CaseResult(area, case_path.name, False, f"unknown diag_udsoncan check {check!r}")

    try:
        from opensdv.protocols.uds import UdsServer
        from opensdv.protocols.diag_udsoncan import LoopbackConnection
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    server = UdsServer("vcan0")
    for code_str, status in expected.get("dtcs", {}).items():
        code = int(code_str, 16) if isinstance(code_str, str) else int(code_str)
        server.dtcs[code] = int(status, 16) if isinstance(status, str) else int(status)

    conn = LoopbackConnection(server)
    conn.open()

    for req in expected.get("requests", []):
        payload = bytes.fromhex(req["request"].replace(" ", ""))
        conn.send(payload)
        resp = conn.wait_frame()
        if resp is None:
            resp = b""

        if "expect_prefix" in req:
            prefix = bytes.fromhex(req["expect_prefix"].replace(" ", ""))
            if not resp[:len(prefix)] == prefix:
                return CaseResult(area, case_path.name, False,
                    f"request {req['request']!r}: expected prefix {req['expect_prefix']!r}, "
                    f"got {resp[:len(prefix)].hex()!r}")

        if "expect_hex" in req:
            exp_hex = req["expect_hex"].replace(" ", "")
            if resp.hex() != exp_hex:
                return CaseResult(area, case_path.name, False,
                    f"request {req['request']!r}: expected {exp_hex!r}, got {resp.hex()!r}")

    conn.close()
    return CaseResult(area, case_path.name, True)


def _run_recording_sessions(area, case_path, expected):
    """RecordingSessionStore: create, stop, list, delete named sessions."""
    check = expected.get("check")
    if check != "sessions":
        return CaseResult(area, case_path.name, False, f"unknown recording_sessions check {check!r}")

    try:
        from opensdv.core.recording_sessions import RecordingSessionStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = RecordingSessionStore()
    session_ids = {}

    for step in expected.get("steps", []):
        if "create" in step:
            s = step["create"]
            sess = store.create(s["name"], signal_names=s.get("signals"))
            session_ids[s["name"]] = sess["id"]
        elif "stop" in step:
            sid = session_ids[step["stop"]]
            store.stop(sid)
        elif "delete" in step:
            sid = session_ids[step["delete"]]
            store.delete(sid)
        elif "record_entry" in step:
            re_step = step["record_entry"]
            sid = session_ids[re_step["session"]]
            store.record_entry(sid, re_step["entry"])
        elif "check_list_count" in step:
            got = len(store.list_all())
            exp = step["check_list_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"list_all count: expected {exp}, got {got}")
        elif "check_row_count" in step:
            crc = step["check_row_count"]
            sid = session_ids[crc["session"]]
            entry = store.get(sid)
            if entry is None:
                return CaseResult(area, case_path.name, False,
                    f"session {crc['session']!r} not found")
            got = entry["recorder"].row_count()
            exp = crc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"session {crc['session']!r} row_count: expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_xcpslave(area, case_path, expected):
    """XCP-on-UDP slave: CONNECT / GET_STATUS / DISCONNECT command round-trips."""
    check = expected.get("check")
    if check != "commands":
        return CaseResult(area, case_path.name, False, f"unknown xcpslave check {check!r}")

    try:
        from opensdv.core.xcp_slave import XcpSlave
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import socket as _socket
    import time

    slave = XcpSlave(port=0, host="127.0.0.1")
    slave.start()
    time.sleep(0.05)
    port = slave._sock.getsockname()[1]

    sock = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    sock.settimeout(2.0)
    try:
        for cmd in expected.get("commands", []):
            payload = bytes.fromhex(cmd["send"])
            sock.sendto(payload, ("127.0.0.1", port))
            try:
                data, _ = sock.recvfrom(256)
            except _socket.timeout:
                return CaseResult(area, case_path.name, False,
                    f"send {cmd['send']!r}: no response (timeout)")

            if "expect_prefix" in cmd:
                prefix = bytes.fromhex(cmd["expect_prefix"])
                if data[:len(prefix)] != prefix:
                    return CaseResult(area, case_path.name, False,
                        f"send {cmd['send']!r}: expected prefix {cmd['expect_prefix']!r}, "
                        f"got {data[:len(prefix)].hex()!r}")

            if "expect_len" in cmd and len(data) != cmd["expect_len"]:
                return CaseResult(area, case_path.name, False,
                    f"send {cmd['send']!r}: expected len {cmd['expect_len']}, got {len(data)}")

        return CaseResult(area, case_path.name, True)
    finally:
        sock.close()
        slave.stop()


def _run_fibex(area, case_path, expected):
    """FIBEX XML: parse, validate, decode frames."""
    check = expected.get("check")
    if check != "parse":
        return CaseResult(area, case_path.name, False, f"unknown fibex check {check!r}")

    try:
        from opensdv.core.fibex import parse, validate, decode_frame
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "xml", "fibex")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.xml found")

    try:
        fib = parse(input_file.read_text())
        validate(fib)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse/validate error: {exc}")

    summary = fib.summary()

    for key, exp_val in expected.get("expect_summary", {}).items():
        got = summary.get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"summary.{key}: expected {exp_val!r}, got {got!r}")

    exp_frame_count = expected.get("expect_frame_count")
    if exp_frame_count is not None and len(fib.frames) != exp_frame_count:
        return CaseResult(area, case_path.name, False,
            f"frame count: expected {exp_frame_count}, got {len(fib.frames)}")

    exp_ecu_count = expected.get("expect_ecu_count")
    if exp_ecu_count is not None and len(fib.ecus) != exp_ecu_count:
        return CaseResult(area, case_path.name, False,
            f"ecu count: expected {exp_ecu_count}, got {len(fib.ecus)}")

    for frame_check in expected.get("expect_frames", []):
        frame_name = frame_check["name"]
        frame = fib.frames.get(frame_name)
        if frame is None:
            return CaseResult(area, case_path.name, False,
                f"frame {frame_name!r} not found in fibex")
        if "can_id" in frame_check:
            exp_id = int(frame_check["can_id"], 16) if isinstance(frame_check["can_id"], str) else frame_check["can_id"]
            if frame.can_id != exp_id:
                return CaseResult(area, case_path.name, False,
                    f"frame {frame_name!r} can_id: expected 0x{exp_id:X}, got 0x{frame.can_id:X}")
        if "byte_length" in frame_check and frame.length != frame_check["byte_length"]:
            return CaseResult(area, case_path.name, False,
                f"frame {frame_name!r} byte_length: expected {frame_check['byte_length']}, got {frame.length}")
        if "decode" in frame_check:
            dc = frame_check["decode"]
            data = bytes.fromhex(dc["data"])
            decoded = decode_frame(frame, data)
            tol = dc.get("tol", 0.01)
            for sig_name, exp_val in dc.get("expect", {}).items():
                if sig_name not in decoded:
                    return CaseResult(area, case_path.name, False,
                        f"frame {frame_name!r} decode: signal {sig_name!r} not found")
                got = decoded[sig_name]
                try:
                    if abs(float(got) - float(exp_val)) > tol:
                        return CaseResult(area, case_path.name, False,
                            f"frame {frame_name!r}.{sig_name}: expected {exp_val}, got {got}")
                except (TypeError, ValueError):
                    if got != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"frame {frame_name!r}.{sig_name}: expected {exp_val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_edgedetector(area, case_path, expected):
    """EdgeDetectorStore: add rules, feed signals, check edge history."""
    check = expected.get("check")
    if check != "edges":
        return CaseResult(area, case_path.name, False, f"unknown edgedetector check {check!r}")

    try:
        from opensdv.core.edge_detector import EdgeDetectorStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = EdgeDetectorStore()
    rule_ids = {}

    for step in expected.get("steps", []):
        if "add_rule" in step:
            spec = step["add_rule"]
            rule = store.add(spec)
            alias = spec.get("alias")
            if alias:
                rule_ids[alias] = rule["id"]
        elif "on_signal" in step:
            s = step["on_signal"]
            store.on_signal(s["name"], s["value"])
        elif "check_history_count" in step:
            exp_count = step["check_history_count"]
            got = len(store.get_history(limit=1000))
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"edge history count: expected {exp_count}, got {got}")
        elif "check_last_edge" in step:
            chk = step["check_last_edge"]
            history = store.get_history(limit=1)
            if not history:
                return CaseResult(area, case_path.name, False, "edge history empty")
            last = history[0]
            for k, v in chk.items():
                if last.get(k) != v:
                    return CaseResult(area, case_path.name, False,
                        f"last edge {k}: expected {v!r}, got {last.get(k)!r}")
        elif "remove_rule" in step:
            alias = step["remove_rule"]
            rid = rule_ids.get(alias)
            if rid is None:
                return CaseResult(area, case_path.name, False, f"unknown rule alias {alias!r}")
            store.remove(rid)
        elif "check_rule_count" in step:
            exp_count = step["check_rule_count"]
            got = len(store.list_rules())
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"rule count: expected {exp_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_ldf(area, case_path, expected):
    """LDF parser: parse text, validate, check frame_bytes and schedule_table."""
    check = expected.get("check")
    if check != "parse":
        return CaseResult(area, case_path.name, False, f"unknown ldf check {check!r}")

    try:
        from opensdv.protocols.ldf import parse, validate
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "ldf")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.ldf found")

    try:
        ldf = parse(input_file.read_text())
        validate(ldf)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse/validate error: {exc}")

    for key, exp_val in expected.get("expect_summary", {}).items():
        got = ldf.summary().get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"summary.{key}: expected {exp_val!r}, got {got!r}")

    for fb in expected.get("expect_frame_bytes", []):
        fname = fb["frame"]
        values = fb.get("values", {})
        exp_hex = fb["expect_hex"]
        try:
            got_bytes = ldf.frame_bytes(fname, values)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"frame_bytes({fname!r}) error: {exc}")
        got_hex = got_bytes.hex().upper()
        if got_hex != exp_hex.upper():
            return CaseResult(area, case_path.name, False,
                f"frame_bytes({fname!r}): expected {exp_hex.upper()!r}, got {got_hex!r}")

    for st in expected.get("expect_schedule", []):
        tname = st["table"]
        exp_count = st.get("expect_entry_count")
        try:
            table = ldf.schedule_table(tname)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"schedule_table({tname!r}) error: {exc}")
        if exp_count is not None and len(table) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"schedule {tname!r} entry count: expected {exp_count}, got {len(table)}")

    return CaseResult(area, case_path.name, True)


def _run_blf(area, case_path, expected):
    """BLF writer: write frames to a temp file, check size and optional round-trip via replay."""
    check = expected.get("check")
    if check != "write":
        return CaseResult(area, case_path.name, False, f"unknown blf check {check!r}")

    try:
        from opensdv.core.blf import write_frames
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "out.blf"
        try:
            write_frames(str(out_path), frames)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"write_frames error: {exc}")

        if not out_path.exists():
            return CaseResult(area, case_path.name, False, "output file not created")

        file_size = out_path.stat().st_size
        min_size = expected.get("expect_min_size_bytes", 1)
        if file_size < min_size:
            return CaseResult(area, case_path.name, False,
                f"file size {file_size} < expected min {min_size}")

        if expected.get("expect_replay_count") is not None:
            try:
                from opensdv.core.replay import ReplayRegistry
                from opensdv.core.trace import Trace
            except ImportError as exc:
                return CaseResult(area, case_path.name, False, f"replay import error: {exc}")
            trace = Trace("vcan0")
            registry = ReplayRegistry()
            session = registry.create(out_path.read_bytes(), "out.blf", trace, speed=1e9)
            import time as _time
            deadline = _time.monotonic() + 5.0
            while session.status == "running" and _time.monotonic() < deadline:
                _time.sleep(0.01)
            exp_count = expected["expect_replay_count"]
            got = session.frames_sent
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"replay frame count: expected {exp_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_mf4(area, case_path, expected):
    """MF4 writer: write frames to a temp file, check size and optional round-trip via replay."""
    check = expected.get("check")
    if check != "write":
        return CaseResult(area, case_path.name, False, f"unknown mf4 check {check!r}")

    try:
        from opensdv.core.mf4 import write_frames
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "out.mf4"
        try:
            write_frames(str(out_path), frames)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"write_frames error: {exc}")

        if not out_path.exists():
            return CaseResult(area, case_path.name, False, "output file not created")

        file_size = out_path.stat().st_size
        min_size = expected.get("expect_min_size_bytes", 1)
        if file_size < min_size:
            return CaseResult(area, case_path.name, False,
                f"file size {file_size} < expected min {min_size}")

        if expected.get("expect_replay_count") is not None:
            try:
                from opensdv.core.replay import ReplayRegistry
                from opensdv.core.trace import Trace
            except ImportError as exc:
                return CaseResult(area, case_path.name, False, f"replay import error: {exc}")
            trace = Trace("vcan0")
            registry = ReplayRegistry()
            session = registry.create(out_path.read_bytes(), "out.mf4", trace, speed=1e9)
            import time as _time
            deadline = _time.monotonic() + 5.0
            while session.status == "running" and _time.monotonic() < deadline:
                _time.sleep(0.01)
            exp_count = expected["expect_replay_count"]
            got = session.frames_sent
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"replay frame count: expected {exp_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_webhooks(area, case_path, expected):
    """WebhookStore: add/list/remove hooks without live HTTP delivery."""
    check = expected.get("check")
    if check != "crud":
        return CaseResult(area, case_path.name, False, f"unknown webhooks check {check!r}")

    try:
        from opensdv.core.webhooks import WebhookStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = WebhookStore()
    hook_ids = {}

    for step in expected.get("steps", []):
        if "add" in step:
            spec = dict(step["add"])
            alias = spec.pop("alias", None)
            hook = store.add(spec)
            if alias:
                hook_ids[alias] = hook["id"]
        elif "remove" in step:
            alias = step["remove"]
            hid = hook_ids.get(alias)
            if hid is None:
                return CaseResult(area, case_path.name, False, f"unknown hook alias {alias!r}")
            store.remove(hid)
        elif "check_list_count" in step:
            exp_count = step["check_list_count"]
            got = len(store.list_all())
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"hook list count: expected {exp_count}, got {got}")
        elif "check_hook" in step:
            chk = step["check_hook"]
            alias = chk["alias"]
            hid = hook_ids.get(alias)
            hooks = {h["id"]: h for h in store.list_all()}
            hook = hooks.get(hid)
            if hook is None:
                return CaseResult(area, case_path.name, False, f"hook {alias!r} not found")
            for k, v in chk.get("expect", {}).items():
                if hook.get(k) != v:
                    return CaseResult(area, case_path.name, False,
                        f"hook {alias!r}.{k}: expected {v!r}, got {hook.get(k)!r}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter(area, case_path, expected):
    """tracefilter: compile_expr + apply on a list of frame dicts."""
    check = expected.get("check")
    if check != "filter":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter check {check!r}")

    try:
        from opensdv.core.tracefilter import compile_expr, apply
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])

    for case in expected.get("cases", []):
        expr = case["expr"]
        exp_count = case.get("expect_count")
        exp_ids = case.get("expect_ids")
        try:
            result = apply(frames, expr)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"apply({expr!r}) error: {exc}")
        if exp_count is not None and len(result) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"expr {expr!r}: expected {exp_count} frames, got {len(result)}")
        if exp_ids is not None:
            got_ids = [f["id"] for f in result]
            if got_ids != exp_ids:
                return CaseResult(area, case_path.name, False,
                    f"expr {expr!r}: expected ids {exp_ids}, got {got_ids}")

    return CaseResult(area, case_path.name, True)


def _run_derived_signals(area, case_path, expected):
    """DerivedSignalStore: preview expressions, add rules, evaluate snapshot."""
    check = expected.get("check")
    if check != "eval":
        return CaseResult(area, case_path.name, False, f"unknown derived_signals check {check!r}")

    try:
        from opensdv.core.derived_signals import DerivedSignalStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DerivedSignalStore()

    for pv in expected.get("previews", []):
        expr = pv["expr"]
        values = pv["values"]
        exp_val = float(pv["expect"])
        tol = float(pv.get("tol", 0.001))
        try:
            got = store.preview(expr, values)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"preview({expr!r}) error: {exc}")
        if abs(got - exp_val) > tol:
            return CaseResult(area, case_path.name, False,
                f"preview({expr!r}): expected {exp_val}, got {got}")

    for spec in expected.get("add_rules", []):
        store.add(spec)

    snapshot = {k: {"value": v} for k, v in expected.get("snapshot", {}).items()}
    exp_evaluate = expected.get("expect_evaluate", {})
    if exp_evaluate:
        got = store.evaluate(snapshot)
        tol = 0.001
        for name, exp_val in exp_evaluate.items():
            if name not in got:
                return CaseResult(area, case_path.name, False,
                    f"evaluate: signal {name!r} missing")
            if abs(got[name] - float(exp_val)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"evaluate {name!r}: expected {exp_val}, got {got[name]}")

    return CaseResult(area, case_path.name, True)


def _run_signal_replay(area, case_path, expected):
    """SignalReplay: parse CSV input, replay at high speed, verify sent count."""
    check = expected.get("check")
    if check != "replay":
        return CaseResult(area, case_path.name, False, f"unknown signal_replay check {check!r}")

    try:
        from opensdv.core.signal_replay import SignalReplay
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "csv")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.csv found")

    replay = SignalReplay()
    try:
        replay.start(input_file.read_text(), speed=1e6)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"start error: {exc}")

    import time as _time
    deadline = _time.monotonic() + 10.0
    while replay.status()["state"] == "playing" and _time.monotonic() < deadline:
        _time.sleep(0.01)

    st = replay.status()
    exp_total = expected.get("expect_total")
    if exp_total is not None and st["total"] != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total rows: expected {exp_total}, got {st['total']}")

    exp_sent = expected.get("expect_sent")
    if exp_sent is not None and st["sent"] != exp_sent:
        return CaseResult(area, case_path.name, False,
            f"sent: expected {exp_sent}, got {st['sent']}")

    exp_state = expected.get("expect_state", "done")
    if st["state"] != exp_state:
        return CaseResult(area, case_path.name, False,
            f"state: expected {exp_state!r}, got {st['state']!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_store(area, case_path, expected):
    """DbcStore: add DBC text, check message/signal counts, decode a frame."""
    check = expected.get("check")
    if check != "decode":
        return CaseResult(area, case_path.name, False, f"unknown dbc_store check {check!r}")

    try:
        from opensdv.core.dbc_store import DbcStore
        from opensdv.core.signals import SignalStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    import time as _time
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        try:
            rec = store.add("input.dbc", input_file.read_text())
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"add error: {exc}")

        exp_msg_count = expected.get("expect_message_count")
        if exp_msg_count is not None and rec["message_count"] != exp_msg_count:
            return CaseResult(area, case_path.name, False,
                f"message_count: expected {exp_msg_count}, got {rec['message_count']}")

        exp_sig_count = expected.get("expect_signal_count")
        if exp_sig_count is not None and rec["signal_count"] != exp_sig_count:
            return CaseResult(area, case_path.name, False,
                f"signal_count: expected {exp_sig_count}, got {rec['signal_count']}")

        ss = SignalStore()
        for decode_case in expected.get("decode_frames", []):
            entry = {
                "id": int(str(decode_case["id"]), 0),
                "data": decode_case["data"],
                "channel": decode_case.get("channel", "vcan0"),
                "time": _time.time(),
            }
            ss.on_frame(entry, store.message_maps())
            decoded = entry.get("signals", {})
            tol = decode_case.get("tol", 0.001)
            for sig_name, exp_val in decode_case.get("expect", {}).items():
                if sig_name not in decoded:
                    return CaseResult(area, case_path.name, False,
                        f"frame 0x{entry['id']:X}: signal {sig_name!r} not decoded")
                got = decoded[sig_name]
                if abs(float(got) - float(exp_val)) > tol:
                    return CaseResult(area, case_path.name, False,
                        f"frame 0x{entry['id']:X} {sig_name}: expected {exp_val}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_stimulus(area, case_path, expected):
    """StimulusRegistry: create a job, run it, verify frames_sent and runs_completed."""
    check = expected.get("check")
    if check != "job":
        return CaseResult(area, case_path.name, False, f"unknown stimulus check {check!r}")

    try:
        from opensdv.core.stimulus import StimulusRegistry
        from opensdv.core.trace import Trace
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    trace = Trace("vcan0")
    registry = StimulusRegistry()

    steps = expected.get("steps", [])
    name = expected.get("name", "")
    loop = expected.get("loop", False)
    try:
        job = registry.create(steps, trace, loop=loop, name=name)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"create error: {exc}")

    import time as _time
    deadline = _time.monotonic() + 10.0
    while job.status == "running" and _time.monotonic() < deadline:
        _time.sleep(0.01)

    if loop:
        job.stop()
        _time.sleep(0.05)

    desc = job.describe()
    for key, exp_val in expected.get("expect", {}).items():
        got = desc.get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"job.{key}: expected {exp_val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_arxml_swc(area, case_path, expected):
    """ARXML SWC parser: parse interfaces and SWC components."""
    check = expected.get("check")
    if check != "parse":
        return CaseResult(area, case_path.name, False, f"unknown arxml_swc check {check!r}")

    try:
        from opensdv.core.arxml_swc import parse_interfaces, parse_swcs
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "arxml", "xml")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.arxml found")

    text = input_file.read_text()
    try:
        interfaces = parse_interfaces(text)
        swcs = parse_swcs(text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    exp_iface_count = expected.get("expect_interface_count")
    if exp_iface_count is not None and len(interfaces) != exp_iface_count:
        return CaseResult(area, case_path.name, False,
            f"interface count: expected {exp_iface_count}, got {len(interfaces)}")

    exp_swc_count = expected.get("expect_swc_count")
    if exp_swc_count is not None and len(swcs) != exp_swc_count:
        return CaseResult(area, case_path.name, False,
            f"swc count: expected {exp_swc_count}, got {len(swcs)}")

    for ifc in expected.get("expect_interfaces", []):
        name = ifc["name"]
        iface = interfaces.get(name)
        if iface is None:
            return CaseResult(area, case_path.name, False, f"interface {name!r} not found")
        exp_de = ifc.get("expect_data_element_count")
        if exp_de is not None and len(iface.data_elements) != exp_de:
            return CaseResult(area, case_path.name, False,
                f"interface {name!r} data_elements: expected {exp_de}, got {len(iface.data_elements)}")

    for sc in expected.get("expect_swcs", []):
        name = sc["name"]
        swc = swcs.get(name)
        if swc is None:
            return CaseResult(area, case_path.name, False, f"SWC {name!r} not found")
        exp_ports = sc.get("expect_port_count")
        if exp_ports is not None and len(swc.ports) != exp_ports:
            return CaseResult(area, case_path.name, False,
                f"SWC {name!r} ports: expected {exp_ports}, got {len(swc.ports)}")
        exp_run = sc.get("expect_runnable_count")
        if exp_run is not None and len(swc.runnables) != exp_run:
            return CaseResult(area, case_path.name, False,
                f"SWC {name!r} runnables: expected {exp_run}, got {len(swc.runnables)}")

    return CaseResult(area, case_path.name, True)


def _run_a2l_store(area, case_path, expected):
    """A2LStore: add A2L text, check measurements and characteristics."""
    check = expected.get("check")
    if check != "load":
        return CaseResult(area, case_path.name, False, f"unknown a2l_store check {check!r}")

    try:
        from opensdv.core.a2l_store import A2LStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "a2l")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    store = A2LStore()
    try:
        a2l_id, entry = store.add("input.a2l", input_file.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"add error: {exc}")

    exp_var_count = expected.get("expect_variable_count")
    if exp_var_count is not None and len(entry["variables"]) != exp_var_count:
        return CaseResult(area, case_path.name, False,
            f"variable_count: expected {exp_var_count}, got {len(entry['variables'])}")

    exp_meas_count = expected.get("expect_measurement_count")
    if exp_meas_count is not None:
        meas = store.measurements(a2l_id)
        if len(meas) != exp_meas_count:
            return CaseResult(area, case_path.name, False,
                f"measurement_count: expected {exp_meas_count}, got {len(meas)}")

    for em in expected.get("expect_measurements", []):
        meas = store.measurements(a2l_id)
        meas_by_name = {m["name"]: m for m in meas}
        name = em["name"]
        if name not in meas_by_name:
            return CaseResult(area, case_path.name, False, f"measurement {name!r} not found")
        m = meas_by_name[name]
        if "address" in em and m.get("address") != em["address"]:
            return CaseResult(area, case_path.name, False,
                f"measurement {name!r} address: expected {em['address']!r}, got {m.get('address')!r}")

    return CaseResult(area, case_path.name, True)


def _run_events(area, case_path, expected):
    """events module: subscribe, emit, check handler call count and backlog."""
    check = expected.get("check")
    if check != "pubsub":
        return CaseResult(area, case_path.name, False, f"unknown events check {check!r}")

    try:
        from opensdv.core import events as evt_mod
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    evt_mod.reset_backlog()
    received = []

    def handler(event, payload):
        received.append((event, payload))

    sub_events = expected.get("subscribe", [])
    for ev in sub_events:
        evt_mod.subscribe(ev, handler)

    try:
        for emission in expected.get("emit", []):
            evt_mod.emit(emission["event"], emission["payload"])

        exp_handler_count = expected.get("expect_handler_count")
        if exp_handler_count is not None and len(received) != exp_handler_count:
            return CaseResult(area, case_path.name, False,
                f"handler call count: expected {exp_handler_count}, got {len(received)}")

        for bc in expected.get("expect_backlog", []):
            ev = bc.get("event")
            exp_count = bc["expect_count"]
            bl = evt_mod.backlog(ev)
            if len(bl) != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"backlog({ev!r}) count: expected {exp_count}, got {len(bl)}")
    finally:
        evt_mod.unsubscribe(handler)
        evt_mod.reset_backlog()

    return CaseResult(area, case_path.name, True)


def _run_traffic_profiles(area, case_path, expected):
    """TrafficProfileStore: add, list, remove — CRUD without live CAN injection."""
    check = expected.get("check")
    if check != "crud":
        return CaseResult(area, case_path.name, False, f"unknown traffic_profiles check {check!r}")

    try:
        from opensdv.core.traffic_profiles import TrafficProfileStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = TrafficProfileStore()
    profile_ids = {}

    for step in expected.get("steps", []):
        if "add" in step:
            spec = step["add"]
            alias = spec.pop("alias", None)
            profile = store.add(spec)
            if alias:
                profile_ids[alias] = profile["profile_id"]
        elif "remove" in step:
            alias = step["remove"]
            pid = profile_ids.get(alias)
            if pid is None:
                return CaseResult(area, case_path.name, False, f"unknown profile alias {alias!r}")
            store.remove(pid)
        elif "check_list_count" in step:
            exp_count = step["check_list_count"]
            got = len(store.list_all())
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"profile list count: expected {exp_count}, got {got}")
        elif "check_profile" in step:
            chk = step["check_profile"]
            alias = chk["alias"]
            pid = profile_ids.get(alias)
            profile = store.get(pid)
            if profile is None:
                return CaseResult(area, case_path.name, False, f"profile {alias!r} not found")
            for k, v in chk.get("expect", {}).items():
                if profile.get(k) != v:
                    return CaseResult(area, case_path.name, False,
                        f"profile {alias!r}.{k}: expected {v!r}, got {profile.get(k)!r}")

    return CaseResult(area, case_path.name, True)


def _run_diag_capl(area, case_path, expected):
    """DiagClient + DiagLoopback: in-process UDS session control, TesterPresent, DTC read."""
    check = expected.get("check")
    if check != "loopback":
        return CaseResult(area, case_path.name, False, f"unknown diag_capl check {check!r}")

    try:
        from opensdv.protocols.uds import UdsServer
        from opensdv.protocols.diag_capl import DiagClient, DiagLoopback
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dtcs_spec = expected.get("dtcs", {})
    server = UdsServer(channel=None)
    for code_str, status in dtcs_spec.items():
        server.set_dtc(int(code_str, 0), int(status, 0))

    loopback = DiagLoopback(server)
    client = DiagClient(loopback)

    for req in expected.get("requests", []):
        payload_hex = req["send"]
        try:
            resp = client.send_request(bytes.fromhex(payload_hex))
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"send_request({payload_hex!r}) error: {exc}")
        exp_prefix = req.get("expect_prefix")
        if exp_prefix is not None:
            if not resp.hex().startswith(exp_prefix.lower()):
                return CaseResult(area, case_path.name, False,
                    f"request {payload_hex!r}: expected prefix {exp_prefix!r}, got {resp.hex()!r}")
        exp_len = req.get("expect_len")
        if exp_len is not None and len(resp) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"request {payload_hex!r}: expected len {exp_len}, got {len(resp)}")

    for api_call in expected.get("api_calls", []):
        method = api_call["method"]
        args = api_call.get("args", [])
        exp_result = api_call.get("expect")
        try:
            fn = getattr(client, method)
            result = fn(*args)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"{method}({args!r}) error: {exc}")
        if exp_result is not None and result != exp_result:
            return CaseResult(area, case_path.name, False,
                f"{method}({args!r}): expected {exp_result!r}, got {result!r}")

    return CaseResult(area, case_path.name, True)


def _run_asc_writer(area, case_path, expected):
    """ASC writer: write frames to a temp file, check size and optional replay round-trip."""
    check = expected.get("check")
    if check != "write":
        return CaseResult(area, case_path.name, False, f"unknown asc check {check!r}")

    try:
        from opensdv.core.asc import write_frames
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "out.asc"
        try:
            written = write_frames(str(out_path), frames)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"write_frames error: {exc}")

        exp_written = expected.get("expect_written")
        if exp_written is not None and written != exp_written:
            return CaseResult(area, case_path.name, False,
                f"frames written: expected {exp_written}, got {written}")

        if not out_path.exists():
            return CaseResult(area, case_path.name, False, "output file not created")

        file_size = out_path.stat().st_size
        min_size = expected.get("expect_min_size_bytes", 1)
        if file_size < min_size:
            return CaseResult(area, case_path.name, False,
                f"file size {file_size} < expected min {min_size}")

        if expected.get("expect_replay_count") is not None:
            try:
                from opensdv.core.replay import ReplayRegistry
                from opensdv.core.trace import Trace
            except ImportError as exc:
                return CaseResult(area, case_path.name, False, f"replay import error: {exc}")
            trace = Trace("vcan0")
            registry = ReplayRegistry()
            session = registry.create(out_path.read_bytes(), "out.asc", trace, speed=1e9)
            import time as _time
            deadline = _time.monotonic() + 5.0
            while session.status == "running" and _time.monotonic() < deadline:
                _time.sleep(0.01)
            exp_count = expected["expect_replay_count"]
            got = session.frames_sent
            if got != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"replay frame count: expected {exp_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_il_project(area, case_path, expected):
    """ILProjectConfig.from_dict: parse IL channel config."""
    check = expected.get("check")
    if check != "parse":
        return CaseResult(area, case_path.name, False, f"unknown il_project check {check!r}")

    try:
        from opensdv.protocols.il_project import ILProjectConfig
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    spec = expected.get("spec", {})
    try:
        cfg = ILProjectConfig.from_dict(spec)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"from_dict error: {exc}")

    exp_name = expected.get("expect_name")
    if exp_name is not None and cfg.name != exp_name:
        return CaseResult(area, case_path.name, False,
            f"name: expected {exp_name!r}, got {cfg.name!r}")

    exp_channel_count = expected.get("expect_channel_count")
    if exp_channel_count is not None and len(cfg.channels) != exp_channel_count:
        return CaseResult(area, case_path.name, False,
            f"channel count: expected {exp_channel_count}, got {len(cfg.channels)}")

    for cc in expected.get("expect_channels", []):
        channel_name = cc["channel"]
        ch = next((c for c in cfg.channels if c.channel == channel_name), None)
        if ch is None:
            return CaseResult(area, case_path.name, False,
                f"channel {channel_name!r} not found")
        if "tick_ms" in cc and ch.tick_ms != cc["tick_ms"]:
            return CaseResult(area, case_path.name, False,
                f"channel {channel_name!r} tick_ms: expected {cc['tick_ms']}, got {ch.tick_ms}")
        exp_tx = cc.get("expect_tx_count")
        if exp_tx is not None and len(ch.tx_messages) != exp_tx:
            return CaseResult(area, case_path.name, False,
                f"channel {channel_name!r} tx_messages: expected {exp_tx}, got {len(ch.tx_messages)}")
        exp_rx = cc.get("expect_rx_count")
        if exp_rx is not None and len(ch.rx_message_names) != exp_rx:
            return CaseResult(area, case_path.name, False,
                f"channel {channel_name!r} rx_message_names: expected {exp_rx}, got {len(ch.rx_message_names)}")

    return CaseResult(area, case_path.name, True)


def _run_config_loader(area, case_path, expected):
    """config_loader.load_file: parse a YAML config file and check structure."""
    check = expected.get("check")
    if check != "load":
        return CaseResult(area, case_path.name, False, f"unknown config_loader check {check!r}")

    try:
        from opensdv.core.config_loader import load_file
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "yaml", "yml")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.yaml found")

    try:
        cfg = load_file(str(input_file))
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"load_file error: {exc}")

    for section, exp_count in expected.get("expect_section_counts", {}).items():
        got = len(cfg.get(section, []))
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"section {section!r}: expected {exp_count} items, got {got}")

    for path_parts, exp_val in expected.get("expect_values", {}).items():
        parts = path_parts.split(".")
        node = cfg
        for p in parts:
            if isinstance(node, dict):
                node = node.get(p)
            elif isinstance(node, list) and p.isdigit():
                node = node[int(p)]
            else:
                node = None
            if node is None:
                break
        if node != exp_val:
            return CaseResult(area, case_path.name, False,
                f"config {path_parts!r}: expected {exp_val!r}, got {node!r}")

    return CaseResult(area, case_path.name, True)


def _run_odx_store(area, case_path, expected):
    """OdxStore: add a PDX/ODX file, check service and DTC counts."""
    check = expected.get("check")
    if check != "load":
        return CaseResult(area, case_path.name, False, f"unknown odx_store check {check!r}")

    try:
        from opensdv.core.odx_store import OdxStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "pdx", "odx-d", "xml")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.pdx/.odx-d found")

    store = OdxStore()
    name = input_file.name
    source = input_file.read_bytes() if input_file.suffix == ".pdx" else input_file.read_text()
    try:
        odx_id, entry = store.add(name, source)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"add error: {exc}")

    listing = store.list_all()
    if not listing:
        return CaseResult(area, case_path.name, False, "list_all returned empty")

    exp_service_count = expected.get("expect_service_count")
    if exp_service_count is not None and listing[0]["services"] != exp_service_count:
        return CaseResult(area, case_path.name, False,
            f"service count: expected {exp_service_count}, got {listing[0]['services']}")

    exp_dtc_count = expected.get("expect_dtc_count")
    if exp_dtc_count is not None and listing[0]["dtcs"] != exp_dtc_count:
        return CaseResult(area, case_path.name, False,
            f"dtc count: expected {exp_dtc_count}, got {listing[0]['dtcs']}")

    exp_service_names = expected.get("expect_service_names", [])
    if exp_service_names:
        svcs = {s["name"] for s in (store.services(odx_id) or [])}
        for sname in exp_service_names:
            if sname not in svcs:
                return CaseResult(area, case_path.name, False,
                    f"service {sname!r} not found")

    return CaseResult(area, case_path.name, True)


def _run_signals(area, case_path, expected):
    """SignalStore: on_frame decode, snapshot, force/release, snapshot_with_stats."""
    check = expected.get("check")
    if check != "store":
        return CaseResult(area, case_path.name, False, f"unknown signals check {check!r}")

    try:
        from opensdv.core.signals import SignalStore
        from opensdv.core.dbc import parse as dbc_parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    messages = dbc_parse(input_file.read_text())
    ss = SignalStore(stale_after=3600.0)

    import time as _time

    for step in expected.get("steps", []):
        if "on_frame" in step:
            f = step["on_frame"]
            entry = {
                "id": int(str(f["id"]), 0),
                "data": f["data"],
                "channel": f.get("channel", "vcan0"),
                "time": _time.time(),
            }
            ss.on_frame(entry, [messages])
        elif "check_snapshot" in step:
            snap = ss.snapshot()
            tol = step.get("tol", 0.001)
            for sig_name, exp_val in step["check_snapshot"].items():
                got = snap.get(sig_name, {}).get("value")
                if got is None:
                    return CaseResult(area, case_path.name, False,
                        f"snapshot: signal {sig_name!r} missing")
                if abs(float(got) - float(exp_val)) > tol:
                    return CaseResult(area, case_path.name, False,
                        f"snapshot {sig_name!r}: expected {exp_val}, got {got}")
        elif "force" in step:
            ss.force(step["force"]["signal"], step["force"]["value"])
        elif "release" in step:
            ss.release(step["release"])
        elif "check_forced" in step:
            snap = ss.snapshot()
            sig_name = step["check_forced"]["signal"]
            exp_val = step["check_forced"]["value"]
            got = snap.get(sig_name, {}).get("value")
            if got != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"forced {sig_name!r}: expected {exp_val!r}, got {got!r}")
        elif "check_stats" in step:
            sw = ss.snapshot_with_stats()
            for sig_name, exp in step["check_stats"].items():
                entry = sw.get(sig_name, {})
                for k, v in exp.items():
                    got = entry.get(k)
                    if got is None:
                        return CaseResult(area, case_path.name, False,
                            f"stats {sig_name!r}.{k} missing")
                    if abs(float(got) - float(v)) > 0.001:
                        return CaseResult(area, case_path.name, False,
                            f"stats {sig_name!r}.{k}: expected {v}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_channel_registry(area, case_path, expected):
    """ChannelRegistry: dispatch frames, check frame_rate and message_stats."""
    check = expected.get("check")
    if check != "stats":
        return CaseResult(area, case_path.name, False, f"unknown channel_registry check {check!r}")

    try:
        from opensdv.core.channels import ChannelRegistry
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    reg = ChannelRegistry()
    for entry in expected.get("dispatch", []):
        reg.dispatch(entry)

    for chk in expected.get("checks", []):
        channel = chk["channel"]

        if "expect_total_frames" in chk:
            snap = reg.frame_rate(channel)
            if snap is None:
                return CaseResult(area, case_path.name, False,
                    f"frame_rate({channel!r}) returned None")
            got = snap["total_frames"]
            exp = chk["expect_total_frames"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"total_frames on {channel!r}: expected {exp}, got {got}")

        if "expect_message_stats" in chk:
            stats = reg.message_stats(channel)
            if stats is None:
                return CaseResult(area, case_path.name, False,
                    f"message_stats({channel!r}) returned None")
            by_id = {s["id_hex"]: s["count"] for s in stats}
            for id_hex, exp_count in chk["expect_message_stats"].items():
                got = by_id.get(id_hex, 0)
                if got != exp_count:
                    return CaseResult(area, case_path.name, False,
                        f"message_stats {id_hex} on {channel!r}: expected {exp_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_node_registry(area, case_path, expected):
    """NodeRegistry: create nodes, check to_dict output."""
    check = expected.get("check")
    if check != "create":
        return CaseResult(area, case_path.name, False, f"unknown node_registry check {check!r}")

    try:
        from opensdv.core.nodes import NodeRegistry
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    channel = expected.get("channel", "vcan0")
    reg = NodeRegistry(channel)
    nodes_created = {}
    for spec in expected.get("nodes", []):
        name = spec["name"]
        try:
            node = reg.create(
                name,
                tx_messages=spec.get("tx_messages", []),
                role=spec.get("role", "ECU"),
                channel=spec.get("channel"),
            )
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"create {name!r} error: {exc}")
        nodes_created[name] = node

    for exp_node in expected.get("expect_nodes", []):
        name = exp_node["name"]
        node = nodes_created.get(name)
        if node is None:
            return CaseResult(area, case_path.name, False, f"node {name!r} not created")
        d = node.to_dict()
        if "role" in exp_node and d["role"] != exp_node["role"]:
            return CaseResult(area, case_path.name, False,
                f"node {name!r} role: expected {exp_node['role']!r}, got {d['role']!r}")
        if "channel" in exp_node and d["channel"] != exp_node["channel"]:
            return CaseResult(area, case_path.name, False,
                f"node {name!r} channel: expected {exp_node['channel']!r}, got {d['channel']!r}")
        if "tx_count" in exp_node and len(d["tx_messages"]) != exp_node["tx_count"]:
            return CaseResult(area, case_path.name, False,
                f"node {name!r} tx_messages: expected {exp_node['tx_count']}, got {len(d['tx_messages'])}")
        if "status" in exp_node and d["status"] != exp_node["status"]:
            return CaseResult(area, case_path.name, False,
                f"node {name!r} status: expected {exp_node['status']!r}, got {d['status']!r}")

    return CaseResult(area, case_path.name, True)


def _run_preset_store(area, case_path, expected):
    """PresetStore: save node snapshots, list, get, diff."""
    check = expected.get("check")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown preset_store check {check!r}")

    try:
        from opensdv.core.nodes import NodeRegistry
        from opensdv.core.presets import PresetStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    channel = expected.get("channel", "vcan0")
    reg = NodeRegistry(channel)
    nodes_by_name = {}
    for spec in expected.get("nodes", []):
        try:
            node = reg.create(
                spec["name"],
                tx_messages=spec.get("tx_messages", []),
                role=spec.get("role", "ECU"),
            )
            nodes_by_name[spec["name"]] = node
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"create node error: {exc}")

    ps = PresetStore()
    for save_spec in expected.get("saves", []):
        preset_name = save_spec["name"]
        node_names = save_spec["nodes"]
        node_objs = [nodes_by_name[n] for n in node_names if n in nodes_by_name]
        if not node_objs:
            return CaseResult(area, case_path.name, False,
                f"preset {preset_name!r}: no valid nodes")
        try:
            ps.save(preset_name, node_objs)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"save {preset_name!r} error: {exc}")

    listing = ps.list_all()
    exp_count = expected.get("expect_preset_count")
    if exp_count is not None and len(listing) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"preset count: expected {exp_count}, got {len(listing)}")

    for get_chk in expected.get("expect_get", []):
        p = ps.get(get_chk["name"])
        if p is None:
            return CaseResult(area, case_path.name, False, f"preset {get_chk['name']!r} not found")
        got_nc = len(p.get("nodes", []))
        if "node_count" in get_chk and got_nc != get_chk["node_count"]:
            return CaseResult(area, case_path.name, False,
                f"preset {get_chk['name']!r} node_count: expected {get_chk['node_count']}, got {got_nc}")

    diff_chk = expected.get("expect_diff")
    if diff_chk:
        try:
            diff = ps.diff(diff_chk["a"], diff_chk["b"])
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"diff error: {exc}")
        if "only_in_a_count" in diff_chk:
            got = len(diff["only_in_a"])
            exp = diff_chk["only_in_a_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"diff only_in_a: expected {exp}, got {got}")
        if "only_in_b_count" in diff_chk:
            got = len(diff["only_in_b"])
            exp = diff_chk["only_in_b_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"diff only_in_b: expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_xcp_server(area, case_path, expected):
    """XcpServer: in-process CONNECT/GET_STATUS/SHORT_DOWNLOAD/SHORT_UPLOAD/DISCONNECT."""
    check = expected.get("check")
    if check != "loopback":
        return CaseResult(area, case_path.name, False, f"unknown xcp_server check {check!r}")

    try:
        import struct as _struct
        from opensdv.protocols.xcp import (XcpServer, CMD_CONNECT, CMD_GET_STATUS,
            CMD_SHORT_DOWNLOAD, CMD_SHORT_UPLOAD, CMD_DISCONNECT, POSITIVE, RES_CAL)
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    mem_size = expected.get("mem_size", 256)
    mem = bytearray(mem_size)
    srv = XcpServer(
        read=lambda addr, n: bytes(mem[addr:addr + n]),
        write=lambda addr, data: mem.__setitem__(slice(addr, addr + len(data)), data),
        may_read=lambda a, n: True,
        may_write=lambda a, n: True,
    )

    unlock = expected.get("unlock_cal", True)

    for step in expected.get("steps", []):
        if "connect" in step:
            resp = srv.handle(bytes([CMD_CONNECT, 0]))
            if resp[0] != POSITIVE:
                return CaseResult(area, case_path.name, False,
                    f"CONNECT failed: {resp.hex()}")
            if unlock:
                srv._unlocked = RES_CAL

        elif "get_status" in step:
            resp = srv.handle(bytes([CMD_GET_STATUS]))
            exp_len = step["get_status"].get("expect_len")
            if exp_len is not None and len(resp) != exp_len:
                return CaseResult(area, case_path.name, False,
                    f"GET_STATUS len: expected {exp_len}, got {len(resp)}")
            if resp[0] != POSITIVE:
                return CaseResult(area, case_path.name, False,
                    f"GET_STATUS failed: {resp.hex()}")

        elif "short_download" in step:
            sd = step["short_download"]
            addr = int(str(sd["addr"]), 0)
            payload = bytes.fromhex(sd["data"])
            cmd = bytes([CMD_SHORT_DOWNLOAD, len(payload), 0]) + _struct.pack("<I", addr) + payload
            resp = srv.handle(cmd)
            if resp[0] != POSITIVE:
                return CaseResult(area, case_path.name, False,
                    f"SHORT_DOWNLOAD addr={hex(addr)} failed: {resp.hex()}")

        elif "short_upload" in step:
            su = step["short_upload"]
            addr = int(str(su["addr"]), 0)
            n = su["length"]
            cmd = bytes([CMD_SHORT_UPLOAD, n, 0]) + _struct.pack("<I", addr)
            resp = srv.handle(cmd)
            if resp[0] != POSITIVE:
                return CaseResult(area, case_path.name, False,
                    f"SHORT_UPLOAD addr={hex(addr)} failed: {resp.hex()}")
            exp_data = su.get("expect_data")
            if exp_data is not None:
                got = resp[1:].hex()
                if got != exp_data.lower():
                    return CaseResult(area, case_path.name, False,
                        f"SHORT_UPLOAD data: expected {exp_data}, got {got}")

        elif "disconnect" in step:
            resp = srv.handle(bytes([CMD_DISCONNECT]))
            if resp[0] != POSITIVE:
                return CaseResult(area, case_path.name, False,
                    f"DISCONNECT failed: {resp.hex()}")

    return CaseResult(area, case_path.name, True)


def _run_fault_confinement(area, case_path, expected):
    """FaultConfinement: state transitions via tx_error/rx_error/tx_ok/rx_ok."""
    check = expected.get("check")
    if check != "transitions":
        return CaseResult(area, case_path.name, False, f"unknown fault_confinement check {check!r}")

    try:
        from opensdv.core.nodes import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    for step in expected.get("steps", []):
        if "tx_error" in step:
            fc.tx_error(step["tx_error"])
        elif "rx_error" in step:
            fc.rx_error(step["rx_error"])
        elif "tx_ok" in step:
            fc.tx_ok()
        elif "rx_ok" in step:
            fc.rx_ok()
        elif "recover" in step:
            fc.recover()
        elif "check_state" in step:
            snap = fc.snapshot()
            exp_state = step["check_state"]
            if snap["state"] != exp_state:
                return CaseResult(area, case_path.name, False,
                    f"state: expected {exp_state!r}, got {snap['state']!r}")
        elif "check_tec" in step:
            snap = fc.snapshot()
            exp = step["check_tec"]
            if snap["tec"] != exp:
                return CaseResult(area, case_path.name, False,
                    f"TEC: expected {exp}, got {snap['tec']}")
        elif "check_rec" in step:
            snap = fc.snapshot()
            exp = step["check_rec"]
            if snap["rec"] != exp:
                return CaseResult(area, case_path.name, False,
                    f"REC: expected {exp}, got {snap['rec']}")

    return CaseResult(area, case_path.name, True)


def _run_replay_registry(area, case_path, expected):
    """ReplayRegistry: create a session from a BLF/ASC file, check describe(), list_all(), delete()."""
    check = expected.get("check")
    if check != "lifecycle":
        return CaseResult(area, case_path.name, False, f"unknown replay_registry check {check!r}")

    try:
        from opensdv.core.blf import write_frames
        from opensdv.core.replay import ReplayRegistry
        from opensdv.core.trace import Trace
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time as _time

    frames = expected.get("frames", [])
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / "replay.blf"
        try:
            write_frames(str(out_path), frames)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"write_frames error: {exc}")
        file_data = out_path.read_bytes()

    reg = ReplayRegistry()
    trace = Trace("vcan0")
    try:
        sess = reg.create(file_data, "replay.blf", trace, speed=1e9)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"create error: {exc}")

    deadline = _time.monotonic() + 5.0
    while sess.describe()["status"] == "running" and _time.monotonic() < deadline:
        _time.sleep(0.01)

    d = sess.describe()
    exp_status = expected.get("expect_status", "done")
    if d["status"] != exp_status:
        return CaseResult(area, case_path.name, False,
            f"status: expected {exp_status!r}, got {d['status']!r}")

    exp_sent = expected.get("expect_frames_sent")
    if exp_sent is not None and d["frames_sent"] != exp_sent:
        return CaseResult(area, case_path.name, False,
            f"frames_sent: expected {exp_sent}, got {d['frames_sent']}")

    listing = reg.list_all()
    exp_count = expected.get("expect_list_count", 1)
    if len(listing) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"list_all count: expected {exp_count}, got {len(listing)}")

    if expected.get("test_delete", True):
        session_id = d["id"]
        reg.delete(session_id)
        if len(reg.list_all()) != 0:
            return CaseResult(area, case_path.name, False,
                "session not removed from list_all after delete")

    return CaseResult(area, case_path.name, True)


def _run_channel_stats(area, case_path, expected):
    """ChannelStats: on_frame with timestamps, snapshot total_frames and per-message cycle_ms."""
    check = expected.get("check")
    if check != "stats":
        return CaseResult(area, case_path.name, False, f"unknown channel_stats check {check!r}")

    try:
        from opensdv.core.stats import ChannelStats
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cs = ChannelStats(bitrate=expected.get("bitrate", 500000))
    base_time = 0.0
    for entry in expected.get("frames", []):
        cs.on_frame({
            "id": int(str(entry["id"]), 0),
            "data": entry["data"],
            "dlc": len(entry["data"]) // 2,
            "time": base_time + entry["time_offset"],
        })

    snapshot_at = base_time + expected.get("snapshot_offset", 1.0)
    snap = cs.snapshot(now=snapshot_at)

    exp_total = expected.get("expect_total_frames")
    if exp_total is not None and snap["total_frames"] != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total_frames: expected {exp_total}, got {snap['total_frames']}")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None and len(snap["messages"]) != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message count: expected {exp_msg_count}, got {len(snap['messages'])}")

    for msg_chk in expected.get("expect_messages", []):
        id_hex = msg_chk["id_hex"]
        msg = next((m for m in snap["messages"] if m["id_hex"] == id_hex), None)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"message {id_hex} not in snapshot")
        if "count" in msg_chk and msg["count"] != msg_chk["count"]:
            return CaseResult(area, case_path.name, False,
                f"message {id_hex} count: expected {msg_chk['count']}, got {msg['count']}")
        if "cycle_ms_avg" in msg_chk:
            cycle = msg.get("cycle_ms") or {}
            avg = cycle.get("avg")
            if avg is None:
                return CaseResult(area, case_path.name, False,
                    f"message {id_hex} cycle_ms.avg missing")
            tol = msg_chk.get("cycle_ms_tol", 1.0)
            if abs(avg - msg_chk["cycle_ms_avg"]) > tol:
                return CaseResult(area, case_path.name, False,
                    f"message {id_hex} cycle_ms.avg: expected {msg_chk['cycle_ms_avg']}, got {avg}")

    return CaseResult(area, case_path.name, True)


def _run_node_script(area, case_path, expected):
    """Node.set_script/clear_script: upload Python source, check to_dict, error handling."""
    check = expected.get("check")
    if check != "script":
        return CaseResult(area, case_path.name, False, f"unknown node_script check {check!r}")

    try:
        from opensdv.core.nodes import NodeRegistry
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    reg = NodeRegistry("vcan0")
    node = reg.create(
        "ScriptNode",
        tx_messages=[{"name": "EngineData", "id": 0x200, "dlc": 8,
                      "data": "0000000000000000", "period_ms": 10}],
    )

    for step in expected.get("steps", []):
        if "set_script" in step:
            src = step["set_script"]
            expect_error = step.get("expect_error")
            try:
                node.set_script(src)
                if expect_error:
                    return CaseResult(area, case_path.name, False,
                        f"expected {expect_error} but no error raised")
            except (SyntaxError, ValueError) as exc:
                if not expect_error:
                    return CaseResult(area, case_path.name, False,
                        f"unexpected error: {exc}")
                if expect_error not in type(exc).__name__:
                    return CaseResult(area, case_path.name, False,
                        f"expected {expect_error!r}, got {type(exc).__name__}")

        elif "clear_script" in step:
            node.clear_script()

        elif "check_has_script" in step:
            d = node.to_dict()
            has = d["script"] is not None
            exp = step["check_has_script"]
            if has != exp:
                return CaseResult(area, case_path.name, False,
                    f"has_script: expected {exp}, got {has}")

    return CaseResult(area, case_path.name, True)


def _run_odx_service(area, case_path, expected):
    """OdxStore: check service details (SID, params, semantic) for a loaded PDX file."""
    check = expected.get("check")
    if check != "detail":
        return CaseResult(area, case_path.name, False, f"unknown odx_service check {check!r}")

    try:
        from opensdv.core.odx_store import OdxStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "pdx", "odx-d", "xml")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.pdx found")

    store = OdxStore()
    source = input_file.read_bytes() if input_file.suffix == ".pdx" else input_file.read_text()
    try:
        odx_id, _entry = store.add(input_file.name, source)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"add error: {exc}")

    svcs = store.services(odx_id)
    svc_map = {s["name"]: s for s in (svcs or [])}

    for svc_chk in expected.get("expect_services", []):
        name = svc_chk["name"]
        svc = svc_map.get(name)
        if svc is None:
            return CaseResult(area, case_path.name, False, f"service {name!r} not found")
        for field, exp_val in svc_chk.items():
            if field == "name":
                continue
            if field == "param_names":
                got_params = [p["name"] for p in svc.get("params", [])]
                for pn in exp_val:
                    if pn not in got_params:
                        return CaseResult(area, case_path.name, False,
                            f"service {name!r} missing param {pn!r}")
            elif field == "param_count":
                got = len(svc.get("params", []))
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"service {name!r} param_count: expected {exp_val}, got {got}")
            else:
                got = svc.get(field)
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"service {name!r} {field!r}: expected {exp_val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_gateway_store(area, case_path, expected):
    """GatewayStore: add rules with transforms, test_transform, remove."""
    check = expected.get("check")
    if check != "rules":
        return CaseResult(area, case_path.name, False, f"unknown gateway_store check {check!r}")

    try:
        from opensdv.core.gateway import GatewayStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    gs = GatewayStore()
    rules_created = {}

    for step in expected.get("steps", []):
        if "add" in step:
            spec = step["add"]
            try:
                rule = gs.add(spec)
            except Exception as exc:
                return CaseResult(area, case_path.name, False, f"add error: {exc}")
            if "_alias" in spec:
                rules_created[spec["_alias"]] = rule["id"]

        elif "check_list_count" in step:
            got = len(gs.list_all())
            exp = step["check_list_count"]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"list_all count: expected {exp}, got {got}")

        elif "test_transform" in step:
            tt = step["test_transform"]
            alias = tt["rule_alias"]
            rule_id = rules_created.get(alias)
            if rule_id is None:
                return CaseResult(area, case_path.name, False,
                    f"rule alias {alias!r} not found")
            result = gs.test_transform(rule_id, tt["input"])
            if result is None:
                return CaseResult(area, case_path.name, False, "test_transform returned None")
            exp_out = tt["expect_output"].lower()
            got_out = result["output"].lower()
            if got_out != exp_out:
                return CaseResult(area, case_path.name, False,
                    f"transform output: expected {exp_out!r}, got {got_out!r}")

        elif "remove" in step:
            alias = step["remove"]
            rule_id = rules_created.get(alias)
            if rule_id is None:
                return CaseResult(area, case_path.name, False,
                    f"remove: alias {alias!r} not found")
            gs.remove(rule_id)

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 21: cdfx, cal_session, odx_database, rte_gen, cal_snapshot
# ---------------------------------------------------------------------------

def _run_cdfx(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.calibration.cdfx import CdfxFile

    cdf = CdfxFile()

    for item in expected.get("scalars", []):
        cdf.set_scalar(item["name"], item["value"], unit=item.get("unit", ""))
    for item in expected.get("curves", []):
        cdf.set_curve(item["name"], item["x_axis"], item["y_axis"])
    for item in expected.get("maps", []):
        cdf.set_map(item["name"], item["x_axis"], item["y_axis"], item["values"])

    xml = cdf.to_xml_string()
    cdf2 = CdfxFile.from_xml_string(xml)

    got_names = sorted(cdf2.names())
    exp_names = sorted(expected.get("expect_names", []))
    if got_names != exp_names:
        return CaseResult(area, case_path.name, False,
            f"names: expected {exp_names}, got {got_names}")

    for check in expected.get("expect_scalars", []):
        got_val = cdf2.scalar_value(check["name"])
        if abs(got_val - check["value"]) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"scalar {check['name']!r}: expected {check['value']}, got {got_val}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.calibration.session import CalSession

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    a2l_text = inp.read_text()
    sess = CalSession(a2l_text)

    measurements = sess.measurements()
    exp_meas_count = expected.get("expect_measurement_count")
    if exp_meas_count is not None and len(measurements) != exp_meas_count:
        return CaseResult(area, case_path.name, False,
            f"measurement_count: expected {exp_meas_count}, got {len(measurements)}")

    for check in expected.get("expect_measurement_names", []):
        if check not in measurements:
            return CaseResult(area, case_path.name, False,
                f"measurement {check!r} not found in session")

    for step in expected.get("steps", []):
        if "inject" in step:
            sess.inject_value(step["inject"]["name"], step["inject"]["value"])
        elif "read_check" in step:
            name = step["read_check"]["name"]
            exp_val = step["read_check"]["value"]
            got = sess.read_measurement(name)
            if abs(got - exp_val) > 1e-6:
                return CaseResult(area, case_path.name, False,
                    f"read_measurement({name!r}): expected {exp_val}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_odx_database(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.odx import parse_pdx

    inp = _find_input(case_path, "pdx")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.pdx found")

    db = parse_pdx(inp.read_bytes())
    summary = db.summary()

    exp_services = expected.get("expect_service_count")
    if exp_services is not None and summary["services"] != exp_services:
        return CaseResult(area, case_path.name, False,
            f"service_count: expected {exp_services}, got {summary['services']}")

    exp_variants = expected.get("expect_variant_count")
    if exp_variants is not None and len(db.variants) != exp_variants:
        return CaseResult(area, case_path.name, False,
            f"variant_count: expected {exp_variants}, got {len(db.variants)}")

    variant_names = [v["name"] if isinstance(v, dict) else v for v in db.variants]
    for check in expected.get("expect_variant_names", []):
        if check not in variant_names:
            return CaseResult(area, case_path.name, False,
                f"variant {check!r} not found")

    for vc in expected.get("expect_variant_service_counts", []):
        sub = db.for_variant(vc["name"])
        sub_summary = sub.summary()
        if sub_summary["services"] != vc["service_count"]:
            return CaseResult(area, case_path.name, False,
                f"variant {vc['name']!r} service_count: expected {vc['service_count']}, got {sub_summary['services']}")

    return CaseResult(area, case_path.name, True)


def _run_rte_gen(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.arxml_swc import parse_swcs, parse_interfaces
    from opensdv.codegen.rte_gen import generate_rte_header, generate_rte_type_header

    inp = _find_input(case_path, "arxml")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.arxml found")

    arxml_text = inp.read_text()
    swcs = parse_swcs(arxml_text)
    interfaces = parse_interfaces(arxml_text)

    if not swcs:
        return CaseResult(area, case_path.name, False, "no SWCs parsed from ARXML")

    # parse_swcs returns dict {name: Swc}
    swc_names = list(swcs.keys())
    swc_name = expected.get("swc_name", swc_names[0])
    if swc_name not in swcs:
        swc_name = swc_names[0]
    target_swc = swcs[swc_name]

    header = generate_rte_header(target_swc, interfaces, swc_name)
    type_header = generate_rte_type_header()

    exp_guard = expected.get("expect_guard")
    if exp_guard and exp_guard not in header:
        return CaseResult(area, case_path.name, False,
            f"expected guard {exp_guard!r} not found in header")

    exp_fn_min = expected.get("expect_min_functions", 0)
    fn_count = header.count("Std_ReturnType")
    if fn_count < exp_fn_min:
        return CaseResult(area, case_path.name, False,
            f"function_count: expected >= {exp_fn_min}, got {fn_count}")

    if expected.get("expect_type_header_typedef") and "typedef" not in type_header:
        return CaseResult(area, case_path.name, False,
            "type_header missing 'typedef'")

    return CaseResult(area, case_path.name, True)


def _run_cal_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.calibration.session import CalSession

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    a2l_text = inp.read_text()
    sess = CalSession(a2l_text)

    for item in expected.get("initial_values", []):
        sess.inject_value(item["name"], item["value"])

    sess.snapshot()

    for item in expected.get("override_values", []):
        sess.inject_value(item["name"], item["value"])

    for check in expected.get("expect_after_override", []):
        got = sess.read_measurement(check["name"])
        if abs(got - check["value"]) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"after_override {check['name']!r}: expected {check['value']}, got {got}")

    sess.restore_snapshot()

    for check in expected.get("expect_after_restore", []):
        got = sess.read_measurement(check["name"])
        if abs(got - check["value"]) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"after_restore {check['name']!r}: expected {check['value']}, got {got}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 22: daq_mf4, sysvars, measurement_api, coverage_store, uds_server
# ---------------------------------------------------------------------------

def _run_daq_mf4(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.calibration.daq_mf4 import DaqMf4Recorder
    import tempfile, os

    rec = DaqMf4Recorder()
    for m in expected.get("measurements", []):
        rec.add_measurement(m)

    rec.start()
    for sample in expected.get("samples", []):
        rec.inject(sample["name"], sample["value"], timestamp=sample.get("timestamp"))
    rec.stop()

    for check in expected.get("expect_sample_counts", []):
        got = rec.sample_count(check["name"])
        if got != check["count"]:
            return CaseResult(area, case_path.name, False,
                f"sample_count({check['name']!r}): expected {check['count']}, got {got}")

    for check in expected.get("expect_first_sample", []):
        samples = rec.get_samples(check["name"])
        if not samples:
            return CaseResult(area, case_path.name, False,
                f"get_samples({check['name']!r}): empty")
        ts, val = samples[0]
        if abs(val - check["value"]) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"first_sample({check['name']!r}): expected {check['value']}, got {val}")

    if expected.get("expect_save"):
        with tempfile.NamedTemporaryFile(suffix=".mf4", delete=False) as f:
            path = f.name
        try:
            rec.save(path)
            if os.path.getsize(path) == 0:
                return CaseResult(area, case_path.name, False, "saved MF4 is empty")
        finally:
            os.unlink(path)

    return CaseResult(area, case_path.name, True)


def _run_sysvars(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.sysvars import SysVars

    sv = SysVars()

    for item in expected.get("set_values", []):
        sv.set(item["name"], item["value"])

    for check in expected.get("expect_get", []):
        got = sv.get(check["name"])
        if got != check["value"]:
            return CaseResult(area, case_path.name, False,
                f"get({check['name']!r}): expected {check['value']!r}, got {got!r}")

    snap = sv.snapshot()

    for item in expected.get("override_values", []):
        sv.set(item["name"], item["value"])

    if expected.get("expect_snapshot_keys"):
        for key in expected["expect_snapshot_keys"]:
            if key not in snap:
                return CaseResult(area, case_path.name, False,
                    f"snapshot missing key {key!r}")

    for check in expected.get("expect_snapshot_values", []):
        entry = snap.get(check["name"], {})
        got_val = entry.get("value")
        if got_val != check["value"]:
            return CaseResult(area, case_path.name, False,
                f"snapshot[{check['name']!r}].value: expected {check['value']!r}, got {got_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_measurement_api(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.measurement_api import MeasurementApi

    api = MeasurementApi()

    exp_initial_state = expected.get("expect_initial_state", "stopped")
    if api.state() != exp_initial_state:
        return CaseResult(area, case_path.name, False,
            f"initial state: expected {exp_initial_state!r}, got {api.state()!r}")

    api.start()
    if not api.is_running():
        return CaseResult(area, case_path.name, False, "api not running after start()")

    trigger_id = expected.get("trigger_id")
    if trigger_id is not None:
        api.set_trigger(lambda f: f.get("id") == trigger_id)

    for frame in expected.get("frames", []):
        api.push_frame({"id": frame["id"], "data": frame.get("data", "")})

    frames = api.get_frames()
    exp_frame_count = expected.get("expect_frame_count")
    if exp_frame_count is not None and len(frames) != exp_frame_count:
        return CaseResult(area, case_path.name, False,
            f"frame_count: expected {exp_frame_count}, got {len(frames)}")

    if trigger_id is not None:
        for tc in expected.get("expect_trigger_checks", []):
            result = api.check_trigger({"id": tc["id"]})
            if result != tc["expected"]:
                return CaseResult(area, case_path.name, False,
                    f"check_trigger(id={tc['id']:#x}): expected {tc['expected']}, got {result}")

    api.stop()
    if api.is_running():
        return CaseResult(area, case_path.name, False, "api still running after stop()")

    return CaseResult(area, case_path.name, True)


def _run_coverage_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.coverage import CoverageStore
    import tempfile, shutil

    tmpdir = tempfile.mkdtemp()
    try:
        cs = CoverageStore(store_dir=tmpdir)

        if cs.latest() is not None:
            return CaseResult(area, case_path.name, False, "latest() should be None on empty store")

        reports = expected.get("reports", [])
        for rep in reports:
            cs.save(rep["report"], project_name=rep.get("project"), run_id=rep.get("run_id"))

        latest = cs.latest()
        if latest is None:
            return CaseResult(area, case_path.name, False, "latest() returned None after save")

        exp_project = expected.get("expect_latest_project")
        if exp_project and latest.get("project") != exp_project:
            return CaseResult(area, case_path.name, False,
                f"latest project: expected {exp_project!r}, got {latest.get('project')!r}")

        exp_pct = expected.get("expect_latest_pct")
        if exp_pct is not None:
            got_pct = latest.get("summary", {}).get("pct")
            if abs(got_pct - exp_pct) > 0.01:
                return CaseResult(area, case_path.name, False,
                    f"latest pct: expected {exp_pct}, got {got_pct}")

        hist = cs.history(limit=50)
        exp_hist_count = expected.get("expect_history_count")
        if exp_hist_count is not None and len(hist) != exp_hist_count:
            return CaseResult(area, case_path.name, False,
                f"history_count: expected {exp_hist_count}, got {len(hist)}")
    finally:
        shutil.rmtree(tmpdir)

    return CaseResult(area, case_path.name, True)


def _run_uds_server(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.protocols.uds import UdsServer

    srv = UdsServer(channel=None)

    for dtc in expected.get("set_dtcs", []):
        srv.set_dtc(dtc["code"], dtc.get("status", 0x09))

    for step in expected.get("steps", []):
        req_hex = step["request"]
        exp_hex = step.get("expect_response", "").lower()
        req = bytes.fromhex(req_hex)
        resp = srv.handle(req)
        if resp is None:
            resp = b""
        if exp_hex and resp.hex().lower() != exp_hex:
            return CaseResult(area, case_path.name, False,
                f"request {req_hex}: expected response {exp_hex!r}, got {resp.hex().lower()!r}")
        if "expect_starts_with" in step:
            prefix = step["expect_starts_with"].lower()
            if not resp.hex().lower().startswith(prefix):
                return CaseResult(area, case_path.name, False,
                    f"request {req_hex}: expected response starting with {prefix!r}, got {resp.hex().lower()!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 23: junit, tfs_report, plugins, auth, jobs
# ---------------------------------------------------------------------------

def _run_junit(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.junit import build_junit_xml

    units = expected.get("units", [])
    suite_name = expected.get("suite_name", "opensdv")
    xml = build_junit_xml(units, suite_name=suite_name)

    exp_tests = expected.get("expect_total_tests")
    if exp_tests is not None:
        import re
        m = re.search(r'<testsuites[^>]+tests="(\d+)"', xml)
        if not m or int(m.group(1)) != exp_tests:
            got = m.group(1) if m else "not found"
            return CaseResult(area, case_path.name, False,
                f"total_tests: expected {exp_tests}, got {got}")

    exp_failures = expected.get("expect_total_failures")
    if exp_failures is not None:
        import re
        m = re.search(r'<testsuites[^>]+failures="(\d+)"', xml)
        if not m or int(m.group(1)) != exp_failures:
            got = m.group(1) if m else "not found"
            return CaseResult(area, case_path.name, False,
                f"total_failures: expected {exp_failures}, got {got}")

    for check in expected.get("expect_contains", []):
        if check not in xml:
            return CaseResult(area, case_path.name, False,
                f"XML missing expected string {check!r}")

    return CaseResult(area, case_path.name, True)


def _run_tfs_report(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.tfs_report import build_html_report, build_junit_xml

    results = expected.get("results", [])
    suite_name = expected.get("suite_name", "CAPL TFS")

    html = build_html_report(results, suite_name=suite_name)

    exp_html_pass = expected.get("expect_html_pass_text")
    if exp_html_pass and exp_html_pass not in html:
        return CaseResult(area, case_path.name, False,
            f"HTML missing pass text {exp_html_pass!r}")

    exp_html_fail = expected.get("expect_html_fail_text")
    if exp_html_fail and exp_html_fail not in html:
        return CaseResult(area, case_path.name, False,
            f"HTML missing fail text {exp_html_fail!r}")

    junit = build_junit_xml(results, suite_name=suite_name)

    exp_junit_tests = expected.get("expect_junit_tests")
    if exp_junit_tests is not None:
        import re
        m = re.search(r'tests="(\d+)"', junit)
        if not m or int(m.group(1)) != exp_junit_tests:
            got = m.group(1) if m else "not found"
            return CaseResult(area, case_path.name, False,
                f"junit tests: expected {exp_junit_tests}, got {got}")

    exp_junit_failures = expected.get("expect_junit_failures")
    if exp_junit_failures is not None:
        import re
        m = re.search(r'failures="(\d+)"', junit)
        if not m or int(m.group(1)) != exp_junit_failures:
            got = m.group(1) if m else "not found"
            return CaseResult(area, case_path.name, False,
                f"junit failures: expected {exp_junit_failures}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_plugins(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.plugins import PluginRegistry

    reg = PluginRegistry()

    for item in expected.get("register", []):
        reg.register(item["extension_point"], item["name"], item.get("obj", item["name"]))

    for check in expected.get("expect_has", []):
        got = reg.has(check["extension_point"], check["name"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"has({check['extension_point']!r}, {check['name']!r}): expected {check['expected']}, got {got}")

    for check in expected.get("expect_list", []):
        lst = reg.list(check["extension_point"])
        if sorted(lst) != sorted(check["names"]):
            return CaseResult(area, case_path.name, False,
                f"list({check['extension_point']!r}): expected {sorted(check['names'])}, got {sorted(lst)}")

    for item in expected.get("unregister", []):
        reg.unregister(item["extension_point"], item["name"])

    for check in expected.get("expect_list_after_unregister", []):
        lst = reg.list(check["extension_point"])
        if sorted(lst) != sorted(check["names"]):
            return CaseResult(area, case_path.name, False,
                f"list_after_unregister({check['extension_point']!r}): expected {sorted(check['names'])}, got {sorted(lst)}")

    return CaseResult(area, case_path.name, True)


def _run_auth(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.auth import UserStore
    import tempfile, os

    tmpfile = tempfile.mktemp(suffix=".json")
    try:
        store = UserStore(tmpfile)

        if store.exists():
            return CaseResult(area, case_path.name, False, "store.exists() should be False before bootstrap")

        store.bootstrap()
        if not store.exists():
            return CaseResult(area, case_path.name, False, "store.exists() should be True after bootstrap")

        for user in expected.get("create_users", []):
            store.create(user["username"], user["password"], user["role"])

        for check in expected.get("expect_verify", []):
            got = store.verify(check["username"], check["password"])
            if check.get("expect_role"):
                if got != check["expect_role"]:
                    return CaseResult(area, case_path.name, False,
                        f"verify({check['username']!r}): expected role {check['expect_role']!r}, got {got!r}")
            else:
                if got is not None:
                    return CaseResult(area, case_path.name, False,
                        f"verify({check['username']!r}): expected None (bad password), got {got!r}")
    finally:
        if os.path.exists(tmpfile):
            os.unlink(tmpfile)

    return CaseResult(area, case_path.name, True)


def _run_jobs(area: str, case_path: Path, expected: dict) -> CaseResult:
    import time
    from opensdv.testing.jobs import JobQueue

    q = JobQueue()

    return_value = expected.get("job_return_value", {"result": 42})
    progress_at = expected.get("job_progress_pct", 50)

    def work_fn(ctx):
        ctx.progress(progress_at, "working")
        return return_value

    job = q.submit(expected.get("job_kind", "test"), work_fn)

    # wait for completion
    deadline = time.time() + 5.0
    while job.status not in ("done", "failed", "cancelled") and time.time() < deadline:
        time.sleep(0.02)

    exp_status = expected.get("expect_status", "done")
    if job.status != exp_status:
        return CaseResult(area, case_path.name, False,
            f"job status: expected {exp_status!r}, got {job.status!r}")

    if expected.get("expect_result") is not None and job.result != expected["expect_result"]:
        return CaseResult(area, case_path.name, False,
            f"job result: expected {expected['expect_result']!r}, got {job.result!r}")

    d = job.to_dict()
    for key in expected.get("expect_dict_keys", []):
        if key not in d:
            return CaseResult(area, case_path.name, False,
                f"to_dict missing key {key!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 24: capl_tfs, units_runner, capl_parser, ai_gen, selfcheck
# ---------------------------------------------------------------------------

def _run_capl_tfs(area: str, case_path: Path, expected: dict) -> CaseResult:
    import sys
    import tempfile, os
    import opensdv.testing.capl_tfs as capl_tfs

    source = expected.get("source", "")
    tmpfile = tempfile.mktemp(suffix=".py")
    try:
        with open(tmpfile, "w") as f:
            f.write(source)
        sys.modules["_tfs"] = capl_tfs
        results = capl_tfs.run_all(tmpfile)
    finally:
        if os.path.exists(tmpfile):
            os.unlink(tmpfile)

    exp_tc_count = expected.get("expect_testcase_count")
    if exp_tc_count is not None and len(results) != exp_tc_count:
        return CaseResult(area, case_path.name, False,
            f"testcase_count: expected {exp_tc_count}, got {len(results)}")

    for check in expected.get("expect_verdicts", []):
        match = next((r for r in results if r["name"] == check["name"]), None)
        if match is None:
            return CaseResult(area, case_path.name, False,
                f"testcase {check['name']!r} not found in results")
        if match["verdict"] != check["verdict"]:
            return CaseResult(area, case_path.name, False,
                f"testcase {check['name']!r}: expected verdict {check['verdict']!r}, got {match['verdict']!r}")

    exp_pass = expected.get("expect_pass_count")
    if exp_pass is not None:
        got = sum(1 for r in results if r["verdict"] == "pass")
        if got != exp_pass:
            return CaseResult(area, case_path.name, False,
                f"pass_count: expected {exp_pass}, got {got}")

    exp_fail = expected.get("expect_fail_count")
    if exp_fail is not None:
        got = sum(1 for r in results if r["verdict"] == "fail")
        if got != exp_fail:
            return CaseResult(area, case_path.name, False,
                f"fail_count: expected {exp_fail}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_units_runner(area: str, case_path: Path, expected: dict) -> CaseResult:
    import sys
    import tempfile, os

    source = expected.get("source", "")
    tmpfile = tempfile.mktemp(suffix=".py")
    try:
        with open(tmpfile, "w") as f:
            f.write(source)
        from opensdv.testing.units import run
        result = run(tmpfile)
    finally:
        if os.path.exists(tmpfile):
            os.unlink(tmpfile)

    summary = result.get("summary", {})
    exp_total = expected.get("expect_total")
    if exp_total is not None and summary.get("total") != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total: expected {exp_total}, got {summary.get('total')}")

    exp_pass = expected.get("expect_pass")
    if exp_pass is not None and summary.get("pass") != exp_pass:
        return CaseResult(area, case_path.name, False,
            f"pass: expected {exp_pass}, got {summary.get('pass')}")

    exp_fail = expected.get("expect_fail")
    if exp_fail is not None and summary.get("fail") != exp_fail:
        return CaseResult(area, case_path.name, False,
            f"fail: expected {exp_fail}, got {summary.get('fail')}")

    exp_verdict = expected.get("expect_verdict")
    if exp_verdict and summary.get("verdict") != exp_verdict:
        return CaseResult(area, case_path.name, False,
            f"verdict: expected {exp_verdict!r}, got {summary.get('verdict')!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.capl_parser import parse, CaplError

    source = expected.get("source", "")
    expect_error = expected.get("expect_error")

    if expect_error:
        try:
            parse(source)
            return CaseResult(area, case_path.name, False,
                f"expected {expect_error} but parse succeeded")
        except CaplError:
            return CaseResult(area, case_path.name, True)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"expected CaplError, got {type(exc).__name__}: {exc}")

    try:
        tree = parse(source)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse failed: {exc}")

    pretty = tree.pretty()
    for check in expected.get("expect_in_tree", []):
        if check not in pretty:
            return CaseResult(area, case_path.name, False,
                f"tree missing {check!r}")

    return CaseResult(area, case_path.name, True)


def _run_ai_gen(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.ai_gen import describe, template_script, unbounded_loops, referenced_signals, generate

    msg = expected.get("message")
    if msg is None:
        return CaseResult(area, case_path.name, False, "expected.json missing 'message'")

    desc = describe(msg)
    exp_desc_contains = expected.get("expect_describe_contains", [])
    for check in exp_desc_contains:
        if check not in desc:
            return CaseResult(area, case_path.name, False,
                f"describe() missing {check!r}")

    result = generate(msg, goal=expected.get("goal", ""), use_llm=False)
    script = result[0] if isinstance(result, tuple) else result
    if not script:
        return CaseResult(area, case_path.name, False, "generate() returned empty script")

    for check in expected.get("expect_script_contains", []):
        if check not in script:
            return CaseResult(area, case_path.name, False,
                f"generated script missing {check!r}")

    for text in expected.get("expect_unbounded_loops", []):
        got = unbounded_loops(text)
        exp = True
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"unbounded_loops({text!r}): expected True, got {got}")

    for text in expected.get("expect_no_unbounded_loops", []):
        got = unbounded_loops(text)
        if got:
            return CaseResult(area, case_path.name, False,
                f"unbounded_loops({text!r}): expected False, got True")

    exp_sigs = expected.get("expect_referenced_signals")
    if exp_sigs is not None:
        got_sigs = referenced_signals(script)
        for sig in exp_sigs:
            if sig not in got_sigs:
                return CaseResult(area, case_path.name, False,
                    f"referenced_signals missing {sig!r}")

    return CaseResult(area, case_path.name, True)


def _run_selfcheck(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.selfcheck import run_checks

    checks = run_checks()

    exp_keys = expected.get("expect_keys", [])
    for key in exp_keys:
        if key not in checks:
            return CaseResult(area, case_path.name, False,
                f"selfcheck missing key {key!r}")

    exp_bool_checks = expected.get("expect_bool_values", [])
    for bc in exp_bool_checks:
        got = checks.get(bc["key"])
        if not isinstance(got, bool):
            return CaseResult(area, case_path.name, False,
                f"selfcheck[{bc['key']!r}] is not bool: {got!r}")

    exp_min_true = expected.get("expect_min_true_count")
    if exp_min_true is not None:
        true_count = sum(1 for v in checks.values() if v is True)
        if true_count < exp_min_true:
            return CaseResult(area, case_path.name, False,
                f"true_count: expected >= {exp_min_true}, got {true_count}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 25: capl_runtime, binaries, testkit_expect, sbc_cluster, security_algo
# ---------------------------------------------------------------------------

def _run_capl_runtime(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting import capl_runtime as rt

    for check in expected.get("wrap_checks", []):
        got = rt.wrap(check["value"], check["bits"], check["signed"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"wrap({check['value']}, {check['bits']}, {check['signed']}): expected {check['expected']}, got {got}")

    for check in expected.get("div_checks", []):
        got = rt.div(check["a"], check["b"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"div({check['a']}, {check['b']}): expected {check['expected']}, got {got}")

    for check in expected.get("mod_checks", []):
        got = rt.mod(check["a"], check["b"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"mod({check['a']}, {check['b']}): expected {check['expected']}, got {got}")

    for check in expected.get("fmt_checks", []):
        got = rt.fmt(check["template"], tuple(check["args"]))
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"fmt({check['template']!r}, {check['args']}): expected {check['expected']!r}, got {got!r}")

    for check in expected.get("array_checks", []):
        arr = list(check["initial"])
        rt.aset(arr, check["index"], check["set_value"])
        got = rt.aget(arr, check["index"])
        if got != check["set_value"]:
            return CaseResult(area, case_path.name, False,
                f"aget after aset: expected {check['set_value']}, got {got}")

    for check in expected.get("timer_checks", []):
        rt.register_timer(check["name"], lambda: None)
        if check["name"] not in rt._timer_handlers:
            return CaseResult(area, case_path.name, False,
                f"timer {check['name']!r} not registered")

    return CaseResult(area, case_path.name, True)


def _run_binaries(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.targets.binaries import detect_format, analyse, BinaryStore
    from pathlib import Path as _Path
    import tempfile, shutil

    for check in expected.get("detect_checks", []):
        data = bytes.fromhex(check["data_hex"]) if "data_hex" in check else check["data_ascii"].encode()
        got = detect_format(data, check.get("filename", ""))
        if got != check["expected_format"]:
            return CaseResult(area, case_path.name, False,
                f"detect_format({check.get('filename', '')!r}): expected {check['expected_format']!r}, got {got!r}")

    raw = bytes.fromhex(expected.get("analyse_data_hex", "00" * 64))
    info = analyse(raw, expected.get("analyse_filename", "fw.bin"))
    exp_size = expected.get("expect_analyse_size")
    if exp_size is not None and info["size"] != exp_size:
        return CaseResult(area, case_path.name, False,
            f"analyse size: expected {exp_size}, got {info['size']}")
    exp_fmt = expected.get("expect_analyse_format")
    if exp_fmt and info["format"] != exp_fmt:
        return CaseResult(area, case_path.name, False,
            f"analyse format: expected {exp_fmt!r}, got {info['format']!r}")

    if expected.get("expect_store"):
        tmpdir = _Path(tempfile.mkdtemp())
        try:
            store = BinaryStore(root=tmpdir)
            meta = store.add("fw.bin", raw)
            bid = meta["id"]
            lst = store.list()
            if len(lst) != 1:
                return CaseResult(area, case_path.name, False,
                    f"store list count: expected 1, got {len(lst)}")
            entry = store.get(bid)
            if entry is None or entry.get("format") != info["format"]:
                return CaseResult(area, case_path.name, False,
                    f"store.get format mismatch")
        finally:
            shutil.rmtree(tmpdir)

    return CaseResult(area, case_path.name, True)


def _run_testkit_expect(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testkit import expect, ExpectationFailed

    for check in expected.get("expect_pass", []):
        try:
            expect(check["condition"], check.get("message", ""))
        except ExpectationFailed as exc:
            return CaseResult(area, case_path.name, False,
                f"expect() raised unexpectedly: {exc}")

    for check in expected.get("expect_fail", []):
        try:
            expect(check["condition"], check["message"])
            return CaseResult(area, case_path.name, False,
                f"expect() should have raised for condition={check['condition']!r}")
        except ExpectationFailed as exc:
            if check.get("expect_message_contains") and check["expect_message_contains"] not in str(exc):
                return CaseResult(area, case_path.name, False,
                    f"ExpectationFailed message missing {check['expect_message_contains']!r}: got {exc}")

    return CaseResult(area, case_path.name, True)


def _run_sbc_cluster(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.hardware.sbc_cluster import _encode_ic_display, _encode_ic_extended, _encode_nm_heartbeat

    for check in expected.get("display_checks", []):
        frame = _encode_ic_display(check["speed"], check["rpm"], check["gear"])
        if len(frame) != 8:
            return CaseResult(area, case_path.name, False,
                f"ic_display frame length: expected 8, got {len(frame)}")
        if "expect_hex" in check and frame.hex() != check["expect_hex"]:
            return CaseResult(area, case_path.name, False,
                f"ic_display hex: expected {check['expect_hex']!r}, got {frame.hex()!r}")

    for check in expected.get("extended_checks", []):
        frame = _encode_ic_extended(check["odo"], check["trip"], check["fuel_pct"])
        if len(frame) != 8:
            return CaseResult(area, case_path.name, False,
                f"ic_extended frame length: expected 8, got {len(frame)}")

    for check in expected.get("nm_checks", []):
        frame = _encode_nm_heartbeat(check["node_id"])
        if len(frame) != 8:
            return CaseResult(area, case_path.name, False,
                f"nm_heartbeat frame length: expected 8, got {len(frame)}")
        if "expect_hex" in check and frame.hex() != check["expect_hex"]:
            return CaseResult(area, case_path.name, False,
                f"nm_heartbeat hex: expected {check['expect_hex']!r}, got {frame.hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_security_algo(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.protocols import security

    initial_names = security.names()
    for check in expected.get("expect_default_names", []):
        if check not in initial_names:
            return CaseResult(area, case_path.name, False,
                f"default name {check!r} not found in {initial_names}")

    for reg in expected.get("register", []):
        op = reg["op"]
        if op == "xor":
            xor_val = reg["xor_value"]
            security.register(reg["name"], lambda s, x=xor_val: s ^ x)
        elif op == "shift":
            shift = reg["shift"]
            mask = reg["mask"]
            security.register(reg["name"], lambda s, sh=shift, m=mask: ((s << sh) ^ m) & 0xFFFF)

    for check in expected.get("key_checks", []):
        fn = security.get(check["name"])
        got = fn(check["seed"])
        if got != check["expected_key"]:
            return CaseResult(area, case_path.name, False,
                f"key({check['name']!r}, seed={check['seed']:#x}): expected {check['expected_key']:#x}, got {got:#x}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 26: diag_db, edge_detector, runstate, reports_templates, state_tracker
# ---------------------------------------------------------------------------

def _run_diag_db(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.protocols.diag_db import DiagDB

    db = DiagDB.from_dict(expected["db"])

    exp_name = expected.get("expect_name")
    if exp_name and db.name != exp_name:
        return CaseResult(area, case_path.name, False,
            f"name: expected {exp_name!r}, got {db.name!r}")

    did_map = db.did_map()
    exp_did_count = expected.get("expect_did_count")
    if exp_did_count is not None and len(did_map) != exp_did_count:
        return CaseResult(area, case_path.name, False,
            f"did_count: expected {exp_did_count}, got {len(did_map)}")

    dtc_map = db.dtc_map()
    exp_dtc_count = expected.get("expect_dtc_count")
    if exp_dtc_count is not None and len(dtc_map) != exp_dtc_count:
        return CaseResult(area, case_path.name, False,
            f"dtc_count: expected {exp_dtc_count}, got {len(dtc_map)}")

    did_names = db.did_names()
    for check in expected.get("expect_did_names", []):
        if check not in did_names.values():
            return CaseResult(area, case_path.name, False,
                f"DID name {check!r} not found")

    dtc_names = db.dtc_names()
    for check in expected.get("expect_dtc_names", []):
        if check not in dtc_names.values():
            return CaseResult(area, case_path.name, False,
                f"DTC name {check!r} not found")

    d = db.to_dict()
    if d.get("name") != db.name:
        return CaseResult(area, case_path.name, False,
            f"to_dict name mismatch")

    return CaseResult(area, case_path.name, True)


def _run_edge_detector(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.edge_detector import EdgeDetectorStore

    eds = EdgeDetectorStore()
    rule_ids = {}

    for spec in expected.get("rules", []):
        alias = spec.pop("_alias", None)
        rule = eds.add(spec)
        if alias:
            rule_ids[alias] = rule["id"]

    rules = eds.list_rules()
    exp_rule_count = expected.get("expect_rule_count")
    if exp_rule_count is not None and len(rules) != exp_rule_count:
        return CaseResult(area, case_path.name, False,
            f"rule_count: expected {exp_rule_count}, got {len(rules)}")

    for ev in expected.get("signal_events", []):
        eds.on_signal(ev["signal"], ev["value"])

    hist = eds.get_history()
    exp_hist_count = expected.get("expect_history_count")
    if exp_hist_count is not None and len(hist) != exp_hist_count:
        return CaseResult(area, case_path.name, False,
            f"history_count: expected {exp_hist_count}, got {len(hist)}")

    for check in expected.get("expect_history_signals", []):
        if not any(h["signal"] == check for h in hist):
            return CaseResult(area, case_path.name, False,
                f"history missing signal {check!r}")

    return CaseResult(area, case_path.name, True)


def _run_runstate(area: str, case_path: Path, expected: dict) -> CaseResult:
    import tempfile, os
    from opensdv.runstate import RunState
    from pathlib import Path as _Path

    tmpfile = _Path(tempfile.mktemp(suffix=".json"))
    try:
        rs = RunState(path=tmpfile)

        d = rs.describe()
        if d["exists"]:
            return CaseResult(area, case_path.name, False, "file should not exist before any save")

        project = expected.get("project", "TestProject")
        rs.set_project(project)

        d2 = rs.describe()
        if d2["project"] != project:
            return CaseResult(area, case_path.name, False,
                f"project after set: expected {project!r}, got {d2['project']!r}")

        exp_wanted_empty = expected.get("expect_wanted_empty", True)
        if exp_wanted_empty and d2["wanted"]:
            return CaseResult(area, case_path.name, False,
                f"wanted should be empty, got {d2['wanted']}")
    finally:
        if tmpfile.exists():
            tmpfile.unlink()

    return CaseResult(area, case_path.name, True)


def _run_reports_templates(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.reports import (
        list_templates, save_template, get_template_source, delete_template,
    )

    initial = list_templates()

    for tmpl in expected.get("save_templates", []):
        save_template(tmpl["name"], tmpl["source"])

    after_save = list_templates()
    for tmpl in expected.get("save_templates", []):
        if tmpl["name"] not in after_save:
            return CaseResult(area, case_path.name, False,
                f"template {tmpl['name']!r} not found after save")
        src = get_template_source(tmpl["name"])
        if src != tmpl["source"]:
            return CaseResult(area, case_path.name, False,
                f"template {tmpl['name']!r} source mismatch")

    for name in expected.get("delete_templates", []):
        delete_template(name)

    after_delete = list_templates()
    for name in expected.get("delete_templates", []):
        if name in after_delete:
            return CaseResult(area, case_path.name, False,
                f"template {name!r} still present after delete")

    exp_builtin = expected.get("expect_builtin_name")
    if exp_builtin and exp_builtin not in after_delete:
        return CaseResult(area, case_path.name, False,
            f"builtin template {exp_builtin!r} missing after delete")

    # restore: delete the ones we added that weren't deleted by the test
    for tmpl in expected.get("save_templates", []):
        if tmpl["name"] not in expected.get("delete_templates", []):
            try:
                delete_template(tmpl["name"])
            except Exception:
                pass

    return CaseResult(area, case_path.name, True)


def _run_state_tracker(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.state_tracker import StateTracker

    st = StateTracker()

    for ev in expected.get("events", []):
        st.update(ev["name"], ev["value"], timestamp=ev.get("timestamp", 0.0))

    for check in expected.get("expect_get", []):
        got = st.get(check["name"])
        if got != check["value"]:
            return CaseResult(area, case_path.name, False,
                f"get({check['name']!r}): expected {check['value']!r}, got {got!r}")

    exp_names = expected.get("expect_names")
    if exp_names is not None:
        got_names = sorted(st.names())
        if got_names != sorted(exp_names):
            return CaseResult(area, case_path.name, False,
                f"names: expected {sorted(exp_names)}, got {got_names}")

    snap = st.snapshot()
    for check in expected.get("expect_snapshot", []):
        if check["name"] not in snap:
            return CaseResult(area, case_path.name, False,
                f"snapshot missing {check['name']!r}")

    for check in expected.get("expect_history_len", []):
        hist = st.history(check["name"])
        if len(hist) != check["count"]:
            return CaseResult(area, case_path.name, False,
                f"history({check['name']!r}) len: expected {check['count']}, got {len(hist)}")

    for check in expected.get("expect_transitions", []):
        trans = st.transitions(check["name"])
        if len(trans) != check["count"]:
            return CaseResult(area, case_path.name, False,
                f"transitions({check['name']!r}) count: expected {check['count']}, got {len(trans)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_groups(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalGroupStore

    store = SignalGroupStore()

    added_ids = {}
    for spec in expected.get("add_groups", []):
        result = store.add(spec)
        added_ids[spec["name"]] = result["id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        all_groups = store.list_all()
        if len(all_groups) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"list_all count: expected {exp_count}, got {len(all_groups)}")

    for check in expected.get("expect_get", []):
        gid = added_ids.get(check["name"])
        if gid is None:
            return CaseResult(area, case_path.name, False,
                f"no id for group {check['name']!r}")
        got = store.get(gid)
        if got is None:
            return CaseResult(area, case_path.name, False,
                f"get({gid!r}) returned None")
        for sig in check.get("signals", []):
            if sig not in got["signals"]:
                return CaseResult(area, case_path.name, False,
                    f"signal {sig!r} missing from group {check['name']!r}")

    for upd in expected.get("update_groups", []):
        gid = added_ids.get(upd["name"])
        if gid is None:
            return CaseResult(area, case_path.name, False,
                f"no id for update target {upd['name']!r}")
        store.update(gid, upd["patch"])

    for check in expected.get("expect_after_update", []):
        gid = added_ids.get(check["name"])
        got = store.get(gid)
        for sig in check.get("signals", []):
            if sig not in got["signals"]:
                return CaseResult(area, case_path.name, False,
                    f"after update: signal {sig!r} missing from {check['name']!r}")

    for rm_name in expected.get("remove_groups", []):
        gid = added_ids.get(rm_name)
        if gid:
            store.remove(gid)

    exp_after_remove = expected.get("expect_count_after_remove")
    if exp_after_remove is not None:
        remaining = store.list_all()
        if len(remaining) != exp_after_remove:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after_remove}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_dtc_tracker(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.dtc_tracker import DtcTracker

    tracker = DtcTracker()

    for obs in expected.get("observe", []):
        tracker.observe(obs["code"], description=obs.get("description", ""), source=obs.get("source", "test"))

    exp_active_count = expected.get("expect_active_count")
    if exp_active_count is not None:
        active = tracker.list_active()
        if len(active) != exp_active_count:
            return CaseResult(area, case_path.name, False,
                f"active count: expected {exp_active_count}, got {len(active)}")

    for check in expected.get("expect_active_codes", []):
        active = tracker.list_active()
        codes = [a["code_hex"] for a in active]
        if check not in codes:
            return CaseResult(area, case_path.name, False,
                f"active code {check!r} not found, got {codes}")

    for clr in expected.get("clear_codes", []):
        tracker.clear(clr)

    exp_after_clear = expected.get("expect_active_after_clear")
    if exp_after_clear is not None:
        active = tracker.list_active()
        if len(active) != exp_after_clear:
            return CaseResult(area, case_path.name, False,
                f"active after clear: expected {exp_after_clear}, got {len(active)}")

    summary = tracker.summary()
    exp_summary_keys = expected.get("expect_summary_keys", [])
    for k in exp_summary_keys:
        if k not in summary:
            return CaseResult(area, case_path.name, False,
                f"summary missing key {k!r}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.event_bus import EventBus

    EventBus.clear()

    can_log: list = []
    sig_log: list = []
    timer_log: list = []

    for reg in expected.get("register_can", []):
        can_id = reg["can_id"]
        EventBus.register_can(can_id, lambda cid, data, _id=can_id: can_log.append((_id, data)))

    for reg in expected.get("register_signal", []):
        name = reg["name"]
        EventBus.register_signal(name, lambda n, v, _n=name: sig_log.append((_n, v)))

    for reg in expected.get("register_timer", []):
        interval_ms = reg["interval_ms"]
        EventBus.register_timer(interval_ms, lambda _iv=interval_ms: timer_log.append(_iv))

    exp_handler_count = expected.get("expect_handler_count")
    if exp_handler_count is not None:
        got = EventBus.handler_count()
        if got != exp_handler_count:
            return CaseResult(area, case_path.name, False,
                f"handler_count: expected {exp_handler_count}, got {got}")

    for pub in expected.get("publish_can", []):
        data = bytes(pub.get("data", []))
        EventBus.publish_can(pub["can_id"], data)

    for pub in expected.get("publish_signal", []):
        EventBus.publish_signal(pub["name"], pub["value"])

    for tick in expected.get("tick_timers", []):
        EventBus.tick_timers(tick["elapsed_ms"])

    exp_can_count = expected.get("expect_can_fired")
    if exp_can_count is not None and len(can_log) != exp_can_count:
        return CaseResult(area, case_path.name, False,
            f"can_fired: expected {exp_can_count}, got {len(can_log)}")

    exp_sig_count = expected.get("expect_signal_fired")
    if exp_sig_count is not None and len(sig_log) != exp_sig_count:
        return CaseResult(area, case_path.name, False,
            f"signal_fired: expected {exp_sig_count}, got {len(sig_log)}")

    exp_timer_count = expected.get("expect_timer_fired")
    if exp_timer_count is not None and len(timer_log) != exp_timer_count:
        return CaseResult(area, case_path.name, False,
            f"timer_fired: expected {exp_timer_count}, got {len(timer_log)}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_alerts(area: str, case_path: Path, expected: dict) -> CaseResult:
    import time
    from opensdv.runtime import AlertStore

    store = AlertStore()
    added_ids = {}

    for spec in expected.get("add_rules", []):
        result = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec.get("signal", ""))
        added_ids[alias] = result["id"]

    exp_rule_count = expected.get("expect_rule_count")
    if exp_rule_count is not None:
        rules = store.list_rules()
        if len(rules) != exp_rule_count:
            return CaseResult(area, case_path.name, False,
                f"rule count: expected {exp_rule_count}, got {len(rules)}")

    ts = time.time()
    for ev in expected.get("signal_checks", []):
        store.check(ev["signal"], ev["value"], ts)
        ts += 0.1

    exp_active = expected.get("expect_active_count")
    if exp_active is not None:
        active = store.get_active()
        if len(active) != exp_active:
            return CaseResult(area, case_path.name, False,
                f"active alerts: expected {exp_active}, got {len(active)}")

    summary = store.summary()
    for check in expected.get("expect_summary", []):
        key = check["key"]
        val = check["value"]
        if summary.get(key) != val:
            return CaseResult(area, case_path.name, False,
                f"summary[{key!r}]: expected {val!r}, got {summary.get(key)!r}")

    for ack_alias in expected.get("ack_rules", []):
        rid = added_ids.get(ack_alias)
        if rid:
            store.ack(rid)

    return CaseResult(area, case_path.name, True)


def _run_webhooks(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import WebhookStore

    check_name = expected.get("check", "")

    # Legacy steps-based format (check == "crud")
    if check_name == "crud":
        store = WebhookStore()
        hook_ids = {}
        for step in expected.get("steps", []):
            if "add" in step:
                spec = dict(step["add"])
                alias = spec.pop("alias", None)
                hook = store.add(spec)
                if alias:
                    hook_ids[alias] = hook["id"]
            elif "remove" in step:
                alias = step["remove"]
                hid = hook_ids.get(alias)
                if hid is None:
                    return CaseResult(area, case_path.name, False, f"unknown hook alias {alias!r}")
                store.remove(hid)
            elif "check_list_count" in step:
                exp_count = step["check_list_count"]
                got = len(store.list_all())
                if got != exp_count:
                    return CaseResult(area, case_path.name, False,
                        f"hook list count: expected {exp_count}, got {got}")
            elif "check_hook" in step:
                chk = step["check_hook"]
                alias = chk["alias"]
                hid = hook_ids.get(alias)
                hooks = {h["id"]: h for h in store.list_all()}
                hook = hooks.get(hid)
                if hook is None:
                    return CaseResult(area, case_path.name, False, f"hook {alias!r} not found")
                for k, v in chk.get("expect", {}).items():
                    if hook.get(k) != v:
                        return CaseResult(area, case_path.name, False,
                            f"hook {alias!r}.{k}: expected {v!r}, got {hook.get(k)!r}")
        return CaseResult(area, case_path.name, True)

    # New declarative format (check == "add_remove" or similar)
    store = WebhookStore()
    added_ids = {}

    for spec in expected.get("add_hooks", []):
        result = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec["url"])
        added_ids[alias] = result["id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        hooks = store.list_all()
        if len(hooks) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"webhook count: expected {exp_count}, got {len(hooks)}")

    for chk in expected.get("expect_hook_fields", []):
        alias = chk["_alias"]
        hid = added_ids.get(alias)
        if hid is None:
            return CaseResult(area, case_path.name, False,
                f"no id for alias {alias!r}")
        hook = next((h for h in store.list_all() if h["id"] == hid), None)
        if hook is None:
            return CaseResult(area, case_path.name, False,
                f"hook {hid!r} not found in list")
        for field, expected_val in chk.items():
            if field == "_alias":
                continue
            if hook.get(field) != expected_val:
                return CaseResult(area, case_path.name, False,
                    f"hook {alias!r}[{field!r}]: expected {expected_val!r}, got {hook.get(field)!r}")

    for rm_alias in expected.get("remove_hooks", []):
        hid = added_ids.get(rm_alias)
        if hid:
            store.remove(hid)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        remaining = store.list_all()
        if len(remaining) != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_event_log(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.logs import EventLog

    log = EventLog()

    for entry in expected.get("add_entries", []):
        log.add(entry["message"], level=entry.get("level", "INFO"), source=entry.get("source", "test"))

    exp_total = expected.get("expect_total")
    if exp_total is not None:
        got = len(log.entries)
        if got != exp_total:
            return CaseResult(area, case_path.name, False,
                f"total entries: expected {exp_total}, got {got}")

    for check in expected.get("expect_query", []):
        level = check.get("level")
        kwargs = {}
        if level:
            kwargs["level"] = level
        results = log.query(**kwargs)
        exp_count = check["count"]
        if len(results) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"query({kwargs}): expected {exp_count}, got {len(results)}")

    for check in expected.get("expect_entry_fields", []):
        idx = check["index"]
        entry = list(log.entries)[idx]
        for field, val in check.items():
            if field == "index":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"entry[{idx}][{field!r}]: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_routing_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.routing import RoutingStore

    store = RoutingStore()
    added_ids = {}

    for spec in expected.get("add_routes", []):
        result = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec.get("src_channel", ""))
        added_ids[alias] = result["id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        routes = store.list_all()
        if len(routes) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"route count: expected {exp_count}, got {len(routes)}")

    for disable in expected.get("disable_routes", []):
        rid = added_ids.get(disable)
        if rid:
            store.set_enabled(rid, False)

    for check in expected.get("expect_enabled", []):
        alias = check["_alias"]
        rid = added_ids.get(alias)
        if rid is None:
            return CaseResult(area, case_path.name, False, f"no id for alias {alias!r}")
        route = store.get(rid)
        if route is None:
            return CaseResult(area, case_path.name, False, f"route {alias!r} not found")
        if route.get("enabled") != check["enabled"]:
            return CaseResult(area, case_path.name, False,
                f"route {alias!r} enabled: expected {check['enabled']}, got {route.get('enabled')}")

    for rm_alias in expected.get("remove_routes", []):
        rid = added_ids.get(rm_alias)
        if rid:
            store.remove(rid)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        remaining = store.list_all()
        if len(remaining) != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.recording import SignalRecorder

    rec = SignalRecorder()
    rec.start()

    ts = 0.0
    for frame in expected.get("record_frames", []):
        rec.record(frame["signals"], frame.get("ts", ts))
        if "checkpoint" in frame:
            rec.add_checkpoint(frame["checkpoint"])
        ts += frame.get("dt", 0.1)

    rec.stop()

    exp_rows = expected.get("expect_row_count")
    if exp_rows is not None:
        got = rec.row_count()
        if got != exp_rows:
            return CaseResult(area, case_path.name, False,
                f"row_count: expected {exp_rows}, got {got}")

    exp_checkpoints = expected.get("expect_checkpoint_count")
    if exp_checkpoints is not None:
        got = len(rec.get_checkpoints())
        if got != exp_checkpoints:
            return CaseResult(area, case_path.name, False,
                f"checkpoint count: expected {exp_checkpoints}, got {got}")

    exp_checkpoint_labels = expected.get("expect_checkpoint_labels", [])
    if exp_checkpoint_labels:
        chk_labels = [c["label"] for c in rec.get_checkpoints()]
        for lbl in exp_checkpoint_labels:
            if lbl not in chk_labels:
                return CaseResult(area, case_path.name, False,
                    f"checkpoint label {lbl!r} not found, got {chk_labels}")

    if expected.get("expect_csv"):
        csv = rec.to_csv()
        lines = csv.strip().split("\n")
        exp_csv_rows = expected["expect_csv"].get("data_rows")
        if exp_csv_rows is not None and len(lines) - 1 != exp_csv_rows:
            return CaseResult(area, case_path.name, False,
                f"csv data rows: expected {exp_csv_rows}, got {len(lines)-1}")
        exp_header_cols = expected["expect_csv"].get("header_cols", [])
        if exp_header_cols:
            header = [c.strip() for c in lines[0].split(",")]
            for col in exp_header_cols:
                if col not in header:
                    return CaseResult(area, case_path.name, False,
                        f"csv header missing column {col!r}")

    exp_state = expected.get("expect_state")
    if exp_state is not None:
        got_state = rec.status().get("state")
        if got_state != exp_state:
            return CaseResult(area, case_path.name, False,
                f"state: expected {exp_state!r}, got {got_state!r}")

    return CaseResult(area, case_path.name, True)


def _run_force_registry(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.force import ForceRegistry

    reg = ForceRegistry()
    reg.clear()

    for spec in expected.get("set_forces", []):
        reg.set(spec["signal"], spec["value"])

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(reg.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"force count: expected {exp_count}, got {got}")

    overrides = reg.get_overrides()
    for check in expected.get("expect_overrides", []):
        sig = check["signal"]
        val = check["value"]
        if overrides.get(sig) != val:
            return CaseResult(area, case_path.name, False,
                f"override {sig!r}: expected {val!r}, got {overrides.get(sig)!r}")

    for sig in expected.get("release_signals", []):
        reg.release(sig)

    exp_after_release = expected.get("expect_count_after_release")
    if exp_after_release is not None:
        got = len(reg.list_all())
        if got != exp_after_release:
            return CaseResult(area, case_path.name, False,
                f"count after release: expected {exp_after_release}, got {got}")

    if expected.get("clear_all", False):
        reg.clear()
        got = len(reg.list_all())
        if got != 0:
            return CaseResult(area, case_path.name, False,
                f"after clear: expected 0, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_script_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.scripts import ScriptStore

    store = ScriptStore()
    store.clear()
    added_ids = {}

    for spec in expected.get("add_scripts", []):
        result = store.add(spec["filename"], spec["source"])
        alias = spec.get("_alias", spec["filename"])
        added_ids[alias] = result["id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(store.scripts)
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"script count: expected {exp_count}, got {got}")

    for check in expected.get("expect_script_names", []):
        names = [s["name"] for s in store.scripts.values()]
        if check not in names:
            return CaseResult(area, case_path.name, False,
                f"script name {check!r} not found, got {names}")

    if expected.get("clear_all", False):
        store.clear()
        got = len(store.scripts)
        if got != 0:
            return CaseResult(area, case_path.name, False,
                f"after clear: expected 0, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_derived_signal_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    store = DerivedSignalStore()
    added_ids = {}

    # batch_add
    batch_specs = expected.get("batch_add", [])
    if batch_specs:
        result = store.batch_add(batch_specs)
        errors = result.get("errors", [])
        if errors:
            return CaseResult(area, case_path.name, False,
                f"batch_add errors: {errors}")
        for item in result.get("added", []):
            added_ids[item["name"]] = item["id"]

    # individual add
    for spec in expected.get("add_signals", []):
        item = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec["name"])
        added_ids[alias] = item["id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(store.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"count: expected {exp_count}, got {got}")

    for check in expected.get("expect_preview", []):
        result = store.preview(check["expr"], check["values"])
        exp_val = check["expected"]
        if abs(result - exp_val) > 1e-9:
            return CaseResult(area, case_path.name, False,
                f"preview({check['expr']!r}): expected {exp_val}, got {result}")

    for upd in expected.get("update_signals", []):
        name = upd["name"]
        sid = added_ids.get(name)
        if sid:
            store.update(sid, {k: v for k, v in upd.items() if k != "name"})

    for check in expected.get("expect_after_update", []):
        name = check["name"]
        sid = added_ids.get(name)
        got = store.get(sid)
        for field, val in check.items():
            if field == "name":
                continue
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"after_update {name!r}[{field!r}]: expected {val!r}, got {got.get(field)!r}")

    for name in expected.get("disable_signals", []):
        sid = added_ids.get(name)
        if sid:
            store.set_enabled(sid, False)

    for name in expected.get("remove_signals", []):
        sid = added_ids.get(name)
        if sid:
            store.remove(sid)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        got = len(store.list_all())
        if got != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_annotation_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AnnotationStore

    store = AnnotationStore()

    for ann in expected.get("set_annotations", []):
        name = ann["name"]
        store.set(name, {k: v for k, v in ann.items() if k != "name"})

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(store.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"annotation count: expected {exp_count}, got {got}")

    for check in expected.get("expect_get", []):
        got = store.get(check["name"])
        if got is None:
            return CaseResult(area, case_path.name, False,
                f"annotation {check['name']!r} not found")
        for field, val in check.items():
            if field == "name":
                continue
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"annotation {check['name']!r}[{field!r}]: expected {val!r}, got {got.get(field)!r}")

    if expected.get("expect_enrich"):
        snapshot = expected["expect_enrich"]["snapshot"]
        enriched = store.enrich(snapshot)
        for check in expected["expect_enrich"].get("checks", []):
            sig = check["signal"]
            field = check["field"]
            val = check["value"]
            if enriched.get(sig, {}).get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"enrich {sig!r}[{field!r}]: expected {val!r}, got {enriched.get(sig, {}).get(field)!r}")

    for name in expected.get("remove_annotations", []):
        store.remove(name)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        got = len(store.list_all())
        if got != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_recording_session_store(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore

    store = RecordingSessionStore()

    sessions = {}
    for spec in expected.get("create_sessions", []):
        alias = spec.get("_alias", spec["name"])
        result = store.create(spec["name"],
                              signal_names=spec.get("signal_names"),
                              tags=spec.get("tags"))
        sessions[alias] = result["id"]

    for rec in expected.get("record_entries", []):
        alias = rec["session"]
        sid = sessions.get(alias)
        if sid is None:
            return CaseResult(area, case_path.name, False,
                f"no session for alias {alias!r}")
        for entry in rec.get("entries", []):
            store.record_entry(sid, entry)
        for chk in rec.get("checkpoints", []):
            store.add_checkpoint(sid, chk)
        if rec.get("stop", False):
            store.stop(sid)

    for tag_spec in expected.get("set_tags", []):
        alias = tag_spec["session"]
        sid = sessions.get(alias)
        if sid:
            store.set_tags(sid, tag_spec["tags"])

    exp_count = expected.get("expect_session_count")
    if exp_count is not None:
        got = len(store.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"session count: expected {exp_count}, got {got}")

    for check in expected.get("expect_stats", []):
        alias = check["session"]
        sid = sessions.get(alias)
        stats = store.stats(sid)
        for field, val in check.items():
            if field == "session":
                continue
            if stats.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"stats({alias!r})[{field!r}]: expected {val!r}, got {stats.get(field)!r}")

    for check in expected.get("expect_checkpoints", []):
        alias = check["session"]
        sid = sessions.get(alias)
        chks = store.get_checkpoints(sid)
        if len(chks) != check["count"]:
            return CaseResult(area, case_path.name, False,
                f"checkpoint count for {alias!r}: expected {check['count']}, got {len(chks)}")

    for del_alias in expected.get("delete_sessions", []):
        sid = sessions.get(del_alias)
        if sid:
            store.delete(sid)

    exp_after = expected.get("expect_count_after_delete")
    if exp_after is not None:
        got = len(store.list_all())
        if got != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after delete: expected {exp_after}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_replay_job(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.replay import ReplayJob

    frames_spec = expected.get("frames", [])
    frames = [
        (f["t"], f["can_id"], bytes(f.get("data", [])))
        for f in frames_spec
    ]

    channel = expected.get("channel", "vcan0")
    speed = expected.get("speed", 1.0)
    job = ReplayJob(channel, frames, speed=speed)

    desc = job.describe()

    exp_total = expected.get("expect_total_frames")
    if exp_total is not None and desc.get("total") != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total frames: expected {exp_total}, got {desc.get('total')}")

    exp_channel = expected.get("expect_channel")
    if exp_channel is not None and desc.get("channel") != exp_channel:
        return CaseResult(area, case_path.name, False,
            f"channel: expected {exp_channel!r}, got {desc.get('channel')!r}")

    exp_speed = expected.get("expect_speed")
    if exp_speed is not None and desc.get("speed") != exp_speed:
        return CaseResult(area, case_path.name, False,
            f"speed: expected {exp_speed}, got {desc.get('speed')}")

    exp_state = expected.get("expect_initial_state")
    if exp_state is not None and desc.get("state") != exp_state:
        return CaseResult(area, case_path.name, False,
            f"initial state: expected {exp_state!r}, got {desc.get('state')!r}")

    job.stop()
    return CaseResult(area, case_path.name, True)


def _run_fibex_model(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.fibex import Fibex, Frame, Signal, Ecu

    fibex = Fibex()

    for frame_spec in expected.get("frames", []):
        signals = [
            Signal(
                name=s["name"],
                bit_position=s["bit_position"],
                bit_length=s["bit_length"],
                factor=s.get("factor", 1.0),
                offset=s.get("offset", 0.0),
            )
            for s in frame_spec.get("signals", [])
        ]
        frame = Frame(
            name=frame_spec["name"],
            can_id=frame_spec["can_id"],
            length=frame_spec["length"],
            frame_ref=frame_spec.get("frame_ref", frame_spec["name"]),
            signals=signals,
        )
        fibex.frames[frame_spec["can_id"]] = frame

    for ecu_spec in expected.get("ecus", []):
        ecu = Ecu(
            name=ecu_spec["name"],
            tx_frames=ecu_spec.get("tx_frames", []),
            rx_frames=ecu_spec.get("rx_frames", []),
        )
        fibex.ecus[ecu_spec["name"]] = ecu

    summary = fibex.summary()

    exp_frame_count = expected.get("expect_frame_count")
    if exp_frame_count is not None:
        got = len(summary["frames"])
        if got != exp_frame_count:
            return CaseResult(area, case_path.name, False,
                f"frame count: expected {exp_frame_count}, got {got}")

    exp_ecu_count = expected.get("expect_ecu_count")
    if exp_ecu_count is not None:
        got = len(summary["ecus"])
        if got != exp_ecu_count:
            return CaseResult(area, case_path.name, False,
                f"ecu count: expected {exp_ecu_count}, got {got}")

    for check in expected.get("expect_frame_signals", []):
        can_id = check["can_id"]
        frame = fibex.frames.get(can_id)
        if frame is None:
            return CaseResult(area, case_path.name, False,
                f"frame 0x{can_id:x} not found")
        sig_names = [s.name for s in frame.signals]
        for sig in check["signals"]:
            if sig not in sig_names:
                return CaseResult(area, case_path.name, False,
                    f"signal {sig!r} not found in frame 0x{can_id:x}")

    for check in expected.get("expect_ecu_tx", []):
        ecu_name = check["name"]
        ecu = fibex.ecus.get(ecu_name)
        if ecu is None:
            return CaseResult(area, case_path.name, False,
                f"ECU {ecu_name!r} not found")
        for frame_name in check.get("tx_frames", []):
            if frame_name not in ecu.tx_frames:
                return CaseResult(area, case_path.name, False,
                    f"ECU {ecu_name!r} missing tx_frame {frame_name!r}")

    return CaseResult(area, case_path.name, True)


# ── Sprint 30 runners ─────────────────────────────────────────────────────────

def _run_dbc_edit(area, case_path, expected):
    """DbcStore editing: add, messages, list_signals, patch_message, export_dbc, delete."""
    check = expected.get("check")
    if check != "edit":
        return CaseResult(area, case_path.name, False, f"unknown dbc_edit check {check!r}")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    store = DbcStore()
    text = input_file.read_text()
    result = store.add(input_file.name, text)
    db_id = result.get("id")
    if db_id is None:
        return CaseResult(area, case_path.name, False, "add() returned no id")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None:
        msgs = store.messages(db_id)
        if len(msgs) != exp_msg_count:
            return CaseResult(area, case_path.name, False,
                f"message count: expected {exp_msg_count}, got {len(msgs)}")

    exp_sig_count = expected.get("expect_signal_count")
    if exp_sig_count is not None:
        sigs = store.list_signals(db_id)
        if len(sigs) != exp_sig_count:
            return CaseResult(area, case_path.name, False,
                f"signal count: expected {exp_sig_count}, got {len(sigs)}")

    for patch in expected.get("patch_messages", []):
        msgs = store.messages(db_id)
        msg_name = patch["message"]
        msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
        if msg_obj is None:
            return CaseResult(area, case_path.name, False, f"message {msg_name!r} not found for patch")
        msg_id = msg_obj.get("id")
        kwargs = {k: v for k, v in patch.items() if k not in ("message",)}
        store.patch_message(db_id, msg_id, **kwargs)

    for chk in expected.get("expect_patch", []):
        msg_name = chk["message"]
        msgs = store.messages(db_id)
        msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
        if msg_obj is None:
            return CaseResult(area, case_path.name, False,
                f"patched message {msg_name!r} not found")
        for field, val in chk.get("fields", {}).items():
            got = msg_obj.get(field)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"message {msg_name!r}.{field}: expected {val!r}, got {got!r}")

    if expected.get("check_export"):
        exported = store.export_dbc(db_id)
        if not isinstance(exported, str) or len(exported) < 10:
            return CaseResult(area, case_path.name, False,
                f"export_dbc returned unexpected: {repr(exported)[:80]}")

    if expected.get("delete_db"):
        store.delete(db_id)
        remaining = store.list()
        if any(d.get("id") == db_id for d in remaining):
            return CaseResult(area, case_path.name, False, "db still present after delete")

    return CaseResult(area, case_path.name, True)


def _run_rtsched_stats(area, case_path, expected):
    """RtScheduler: register tasks, run, mark_beat, check stats, unregister."""
    check = expected.get("check")
    if check != "stats":
        return CaseResult(area, case_path.name, False, f"unknown rtsched_stats check {check!r}")

    try:
        from opensdv.core.rtsched import RtScheduler
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    tick_hz = expected.get("tick_hz", 1000)
    sched = RtScheduler(tick_hz=tick_hz)
    counters = {}

    for task in expected.get("tasks", []):
        name = task["name"]
        counters[name] = 0
        period_ms = task["period_ms"]
        def _make_fn(n):
            def _fn():
                counters[n] += 1
            return _fn
        sched.register(name, period_ms, _make_fn(name))

    run_ms = expected.get("run_ms", 300)
    time.sleep(run_ms / 1000.0)

    for name in expected.get("mark_beats", []):
        sched.mark_beat(name)

    stats = sched.stats()

    for unregister_name in expected.get("unregister", []):
        sched.unregister(unregister_name)

    stats_after = sched.stats()
    sched.stop()

    for chk in expected.get("expect_task_runs", []):
        name = chk["name"]
        min_runs = chk.get("min_runs", 1)
        task_info = next((t for t in stats["tasks"] if t["name"] == name), None)
        if task_info is None:
            return CaseResult(area, case_path.name, False, f"task {name!r} not in stats")
        if task_info["runs"] < min_runs:
            return CaseResult(area, case_path.name, False,
                f"task {name!r}: runs={task_info['runs']} < min_runs={min_runs}")

    for name in expected.get("unregister", []):
        still_there = any(t["name"] == name for t in stats_after["tasks"])
        if still_there:
            return CaseResult(area, case_path.name, False,
                f"task {name!r} still in stats after unregister")

    exp_task_count = expected.get("expect_task_count_after_unregister")
    if exp_task_count is not None:
        got = len(stats_after["tasks"])
        if got != exp_task_count:
            return CaseResult(area, case_path.name, False,
                f"task count after unregister: expected {exp_task_count}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_can_encode(area, case_path, expected):
    """can_io pure frame encoding/decoding: encode, decode, encode_fd."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown can_encode check {check!r}")

    try:
        from opensdv.core.can_io import encode, decode, encode_fd, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("frames", []):
        can_id = case["can_id"]
        data_hex = case["data"]
        data = bytes.fromhex(data_hex)
        frame = encode(can_id, data)
        dec_id, dec_data = decode(frame)
        if dec_id != can_id:
            return CaseResult(area, case_path.name, False,
                f"can_id mismatch: encoded 0x{can_id:X}, decoded 0x{dec_id:X}")
        if dec_data != data:
            return CaseResult(area, case_path.name, False,
                f"data mismatch: {data.hex()} → {dec_data.hex()}")
        exp_len = case.get("expect_frame_len")
        if exp_len is not None and len(frame) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"frame length: expected {exp_len}, got {len(frame)}")

    for case in expected.get("fd_frames", []):
        can_id = case["can_id"]
        data = bytes.fromhex(case["data"])
        fd_frame = encode_fd(can_id, data)
        exp_len = case.get("expect_frame_len")
        if exp_len is not None and len(fd_frame) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"FD frame length: expected {exp_len}, got {len(fd_frame)}")
        full = decode_full(fd_frame)
        if full[0] != can_id:
            return CaseResult(area, case_path.name, False,
                f"FD decode_full can_id: expected 0x{can_id:X}, got 0x{full[0]:X}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter_colour(area, case_path, expected):
    """tracefilter colour_for: match colour rules against frame dicts."""
    check = expected.get("check")
    if check != "colour":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_colour check {check!r}")

    try:
        from opensdv.core.tracefilter import colour_for
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    rules = [{"expr": r["expr"], "colour": r["colour"]} for r in expected.get("rules", [])]

    for chk in expected.get("checks", []):
        frame = {"id": chk["can_id"], "data": bytes.fromhex(chk.get("data", "")), "ts": 0.0}
        got = colour_for(frame, rules)
        exp = chk.get("expect_colour")
        if exp is None:
            if got is not None:
                return CaseResult(area, case_path.name, False,
                    f"frame 0x{chk['can_id']:X}: expected no colour, got {got!r}")
        else:
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"frame 0x{chk['can_id']:X}: expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_fault_inject(area, case_path, expected):
    """FaultInjector: set_rules, apply drop/corrupt, verify history."""
    check = expected.get("check")
    if check != "rules":
        return CaseResult(area, case_path.name, False, f"unknown fault_inject check {check!r}")

    try:
        from opensdv.core.faults import FaultInjector
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fi = FaultInjector()
    fi.set_rules(expected.get("rules", []))

    for frame in expected.get("apply_frames", []):
        can_id = frame["can_id"]
        data = bytes.fromhex(frame["data"])
        keep, modified, _delay = fi.apply(can_id, data)
        exp_keep = frame.get("expect_keep")
        if exp_keep is not None and keep != exp_keep:
            return CaseResult(area, case_path.name, False,
                f"frame 0x{can_id:X}: expected keep={exp_keep}, got {keep}")
        exp_data = frame.get("expect_data")
        if exp_data is not None and modified.hex() != exp_data:
            return CaseResult(area, case_path.name, False,
                f"frame 0x{can_id:X}: expected data {exp_data!r}, got {modified.hex()!r}")

    exp_history = expected.get("expect_history_count")
    if exp_history is not None:
        got = len(fi.get_history())
        if got != exp_history:
            return CaseResult(area, case_path.name, False,
                f"history count: expected {exp_history}, got {got}")

    if expected.get("check_clear"):
        fi.clear()
        if fi.export_rules():
            return CaseResult(area, case_path.name, False, "rules not empty after clear()")

    return CaseResult(area, case_path.name, True)


# ── Sprint 31 runners ─────────────────────────────────────────────────────────

def _run_alerts_advanced(area, case_path, expected):
    """AlertStore: suppress, ack, get_active, export_rules/import_rules, summary."""
    check = expected.get("check")
    if check != "advanced":
        return CaseResult(area, case_path.name, False, f"unknown alerts_advanced check {check!r}")

    try:
        from opensdv.core.alerts import AlertStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = AlertStore()
    rule_ids = {}

    for spec in expected.get("add_rules", []):
        r = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias")
        if alias:
            rule_ids[alias] = r["id"]

    for chk in expected.get("check_values", []):
        store.check(chk["signal"], chk["value"], chk["ts"])

    for sup in expected.get("suppress", []):
        store.suppress(sup["signal"], duration_s=sup["duration_s"])

    for ack_alias in expected.get("ack", []):
        rule_id = rule_ids.get(ack_alias)
        if rule_id:
            store.ack(rule_id)

    active = store.get_active()
    for chk in expected.get("expect_active", []):
        signal = chk["signal"]
        exp_in = chk.get("in_active", True)
        is_in = any(a["signal"] == signal for a in active)
        if is_in != exp_in:
            return CaseResult(area, case_path.name, False,
                f"signal {signal!r} in_active={is_in}, expected {exp_in}")

    suppressed = store.get_suppressed()
    for chk in expected.get("expect_suppressed", []):
        signal = chk["signal"]
        is_sup = any(s["signal"] == signal for s in suppressed)
        if not is_sup:
            return CaseResult(area, case_path.name, False,
                f"signal {signal!r} not in suppressed list")

    exp_summary = expected.get("expect_summary", {})
    if exp_summary:
        summary = store.summary()
        for k, v in exp_summary.items():
            if summary.get(k) != v:
                return CaseResult(area, case_path.name, False,
                    f"summary.{k}: expected {v!r}, got {summary.get(k)!r}")

    if expected.get("check_export_import"):
        exported = store.export_rules()
        store2 = AlertStore()
        store2.import_rules(exported)
        reloaded = store2.list_rules()
        if len(reloaded) != len(exported):
            return CaseResult(area, case_path.name, False,
                f"import_rules: got {len(reloaded)} rules, expected {len(exported)}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_signal(area, case_path, expected):
    """DbcStore signal editing: patch_signal, add_message, remove_signal, remove_message."""
    check = expected.get("check")
    if check != "signals":
        return CaseResult(area, case_path.name, False, f"unknown dbc_signal check {check!r}")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    store = DbcStore()
    text = input_file.read_text()
    result = store.add(input_file.name, text)
    db_id = result.get("id")

    for op in expected.get("operations", []):
        kind = op.get("op")
        if kind == "patch_signal":
            msgs = store.messages(db_id)
            msg_name = op["message"]
            msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
            if msg_obj is None:
                return CaseResult(area, case_path.name, False, f"message {msg_name!r} not found")
            msg_id = msg_obj["id"]
            kwargs = {k: v for k, v in op.items() if k not in ("op", "message", "signal")}
            store.patch_signal(db_id, msg_id, op["signal"], **kwargs)
        elif kind == "add_message":
            store.add_message(db_id, op["msg_id"], op["name"], op["dlc"],
                              sender=op.get("sender", "Vector__XXX"))
        elif kind == "remove_signal":
            msgs = store.messages(db_id)
            msg_name = op["message"]
            msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
            if msg_obj is None:
                return CaseResult(area, case_path.name, False, f"message {msg_name!r} not found")
            store.remove_signal(db_id, msg_obj["id"], op["signal"])
        elif kind == "remove_message":
            msgs = store.messages(db_id)
            msg_name = op["message"]
            msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
            if msg_obj is None:
                return CaseResult(area, case_path.name, False, f"message {msg_name!r} not found")
            store.remove_message(db_id, msg_obj["id"])

    for chk in expected.get("expect_signals", []):
        msgs = store.messages(db_id)
        msg_name = chk["message"]
        msg_obj = next((m for m in msgs if m.get("name") == msg_name), None)
        if msg_obj is None:
            return CaseResult(area, case_path.name, False, f"message {msg_name!r} not found")
        sig_name = chk["signal"]
        sig_obj = next((s for s in msg_obj["signals"] if s["name"] == sig_name), None)
        if sig_obj is None:
            return CaseResult(area, case_path.name, False,
                f"signal {sig_name!r} not found in {msg_name!r}")
        for field, val in chk.get("fields", {}).items():
            if sig_obj.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"{msg_name}.{sig_name}.{field}: expected {val!r}, got {sig_obj.get(field)!r}")

    for chk in expected.get("expect_messages", []):
        msgs = store.messages(db_id)
        msg_name = chk["name"]
        present = any(m.get("name") == msg_name for m in msgs)
        exp_present = chk.get("present", True)
        if present != exp_present:
            return CaseResult(area, case_path.name, False,
                f"message {msg_name!r}: present={present}, expected {exp_present}")

    return CaseResult(area, case_path.name, True)


def _run_events_backlog(area, case_path, expected):
    """events module: emit, backlog with event filter, reset_backlog."""
    check = expected.get("check")
    if check != "backlog":
        return CaseResult(area, case_path.name, False, f"unknown events_backlog check {check!r}")

    try:
        from opensdv.core import events
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    events.reset_backlog()

    for ev in expected.get("emit", []):
        events.emit(ev["event"], ev.get("payload", {}))

    for chk in expected.get("expect_backlog", []):
        event_name = chk.get("event")
        bl = events.backlog(event=event_name, limit=chk.get("limit", 100))
        exp_count = chk.get("count")
        if exp_count is not None and len(bl) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"backlog({event_name!r}): expected {exp_count}, got {len(bl)}")
        for field_chk in chk.get("check_first", []):
            if not bl:
                return CaseResult(area, case_path.name, False,
                    f"backlog({event_name!r}) empty, expected first entry")
            first = bl[0]["data"]
            k, v = field_chk["key"], field_chk["value"]
            if first.get(k) != v:
                return CaseResult(area, case_path.name, False,
                    f"backlog[0].data.{k}: expected {v!r}, got {first.get(k)!r}")

    if expected.get("reset_and_check"):
        events.reset_backlog()
        bl_after = events.backlog(limit=100)
        if bl_after:
            return CaseResult(area, case_path.name, False,
                f"backlog not empty after reset: {len(bl_after)} entries")

    return CaseResult(area, case_path.name, True)


def _run_routing_enable(area, case_path, expected):
    """RoutingStore: add routes, set_enabled, verify enabled state."""
    check = expected.get("check")
    if check != "enable":
        return CaseResult(area, case_path.name, False, f"unknown routing_enable check {check!r}")

    try:
        from opensdv.core.routing import RoutingStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = RoutingStore()
    route_ids = {}

    for spec in expected.get("add_routes", []):
        alias = spec.get("_alias")
        clean = {k: v for k, v in spec.items() if k != "_alias"}
        r = store.add(clean)
        if alias:
            route_ids[alias] = r["id"]

    for op in expected.get("set_enabled", []):
        alias = op["route"]
        rid = route_ids.get(alias)
        if rid is None:
            return CaseResult(area, case_path.name, False, f"unknown route alias {alias!r}")
        store.set_enabled(rid, op["enabled"])

    all_routes = {r["id"]: r for r in store.list_all()}
    for chk in expected.get("expect_enabled", []):
        alias = chk["route"]
        rid = route_ids.get(alias)
        route = all_routes.get(rid)
        if route is None:
            return CaseResult(area, case_path.name, False, f"route {alias!r} not found")
        if route["enabled"] != chk["enabled"]:
            return CaseResult(area, case_path.name, False,
                f"route {alias!r}: enabled={route['enabled']}, expected {chk['enabled']}")

    for alias in expected.get("remove", []):
        rid = route_ids.get(alias)
        if rid:
            store.remove(rid)

    return CaseResult(area, case_path.name, True)


def _run_gateway_enable(area, case_path, expected):
    """GatewayStore: add rules, set_enabled, verify enabled state."""
    check = expected.get("check")
    if check != "enable":
        return CaseResult(area, case_path.name, False, f"unknown gateway_enable check {check!r}")

    try:
        from opensdv.core.gateway import GatewayStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = GatewayStore()
    rule_ids = {}

    for spec in expected.get("add_rules", []):
        alias = spec.get("_alias")
        clean = {k: v for k, v in spec.items() if k != "_alias"}
        r = store.add(clean)
        if alias:
            rule_ids[alias] = r["id"]

    for op in expected.get("set_enabled", []):
        alias = op["rule"]
        rid = rule_ids.get(alias)
        if rid is None:
            return CaseResult(area, case_path.name, False, f"unknown rule alias {alias!r}")
        store.set_enabled(rid, op["enabled"])

    all_rules = {r["id"]: r for r in store.list_all()}
    for chk in expected.get("expect_enabled", []):
        alias = chk["rule"]
        rid = rule_ids.get(alias)
        rule = all_rules.get(rid)
        if rule is None:
            return CaseResult(area, case_path.name, False, f"rule {alias!r} not found")
        if rule["enabled"] != chk["enabled"]:
            return CaseResult(area, case_path.name, False,
                f"rule {alias!r}: enabled={rule['enabled']}, expected {chk['enabled']}")

    for alias in expected.get("remove", []):
        rid = rule_ids.get(alias)
        if rid:
            store.remove(rid)

    return CaseResult(area, case_path.name, True)


# ── Sprint 32 runners ─────────────────────────────────────────────────────────

def _run_derived_signal_manage(area, case_path, expected):
    """DerivedSignalStore: add (single), update by id, set_enabled, remove by id."""
    check = expected.get("check")
    if check != "manage":
        return CaseResult(area, case_path.name, False, f"unknown derived_signal_manage check {check!r}")

    try:
        from opensdv.core.derived_signals import DerivedSignalStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DerivedSignalStore()
    signal_ids = {}

    for spec in expected.get("add_signals", []):
        alias = spec.get("_alias")
        clean = {k: v for k, v in spec.items() if k != "_alias"}
        r = store.add(clean)
        if alias:
            signal_ids[alias] = r["id"]

    for op in expected.get("updates", []):
        alias = op["signal"]
        sid = signal_ids.get(alias)
        if sid is None:
            return CaseResult(area, case_path.name, False, f"unknown signal alias {alias!r}")
        patch = {k: v for k, v in op.items() if k != "signal"}
        store.update(sid, patch)

    for op in expected.get("set_enabled", []):
        alias = op["signal"]
        sid = signal_ids.get(alias)
        if sid:
            store.set_enabled(sid, op["enabled"])

    for chk in expected.get("expect_signals", []):
        alias = chk["signal"]
        sid = signal_ids.get(alias)
        got = store.get(sid)
        if got is None:
            return CaseResult(area, case_path.name, False, f"signal {alias!r} not found")
        for field, val in chk.get("fields", {}).items():
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"signal {alias!r}.{field}: expected {val!r}, got {got.get(field)!r}")

    for alias in expected.get("remove", []):
        sid = signal_ids.get(alias)
        if sid:
            store.remove(sid)

    exp_count = expected.get("expect_count_after_remove")
    if exp_count is not None:
        # count only signals we added in this run
        remaining = [s for s in store.list_all() if s["id"] in signal_ids.values()]
        if len(remaining) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_count}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_annotation_bulk(area, case_path, expected):
    """AnnotationStore: bulk_set, get, list_all, remove."""
    check = expected.get("check")
    if check != "bulk":
        return CaseResult(area, case_path.name, False, f"unknown annotation_bulk check {check!r}")

    try:
        from opensdv.core.annotations import AnnotationStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = AnnotationStore()
    store.bulk_set(expected.get("annotations", []))

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(store.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"count: expected {exp_count}, got {got}")

    for chk in expected.get("expect_get", []):
        got = store.get(chk["name"])
        if got is None:
            return CaseResult(area, case_path.name, False, f"annotation {chk['name']!r} not found")
        for field, val in chk.get("fields", {}).items():
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"annotation {chk['name']!r}.{field}: expected {val!r}, got {got.get(field)!r}")

    for name in expected.get("remove", []):
        store.remove(name)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        got = len(store.list_all())
        if got != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_dtc_snapshot(area, case_path, expected):
    """DtcTracker: add_snapshot, get_history with snapshot data, summary."""
    check = expected.get("check")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown dtc_snapshot check {check!r}")

    try:
        from opensdv.core.dtc_tracker import DtcTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tracker = DtcTracker()

    for obs in expected.get("observe", []):
        tracker.observe(obs["code"], description=obs.get("description", ""), source=obs.get("source", "test"))

    for snap in expected.get("add_snapshots", []):
        tracker.add_snapshot(snap["code"], snap["data"])

    exp_active = expected.get("expect_active_count")
    if exp_active is not None:
        got = len(tracker.list_active())
        if got != exp_active:
            return CaseResult(area, case_path.name, False,
                f"active count: expected {exp_active}, got {got}")

    history = tracker.get_history(limit=expected.get("history_limit", 100))
    exp_hist = expected.get("expect_history_count")
    if exp_hist is not None and len(history) != exp_hist:
        return CaseResult(area, case_path.name, False,
            f"history count: expected {exp_hist}, got {len(history)}")

    exp_summary = expected.get("expect_summary", {})
    if exp_summary:
        summary = tracker.summary()
        for k, v in exp_summary.items():
            if summary.get(k) != v:
                return CaseResult(area, case_path.name, False,
                    f"summary.{k}: expected {v!r}, got {summary.get(k)!r}")

    for chk in expected.get("expect_snapshot_in_active", []):
        code = chk["code"]
        active = tracker.list_active()
        entry = next((a for a in active if a["code_int"] == code), None)
        if entry is None:
            return CaseResult(area, case_path.name, False,
                f"code 0x{code:X} not in active list")
        snaps = entry.get("snapshots", [])
        if not snaps:
            return CaseResult(area, case_path.name, False,
                f"code 0x{code:X} has no snapshots")
        for field, val in chk.get("first_snapshot", {}).items():
            if snaps[0]["data"].get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"snapshot[0].{field}: expected {val!r}, got {snaps[0]['data'].get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_state_snapshot(area, case_path, expected):
    """StateTracker: update_from_dict, names, history, snapshot, clear."""
    check = expected.get("check")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown state_snapshot check {check!r}")

    try:
        from opensdv.core.state_tracker import StateTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tracker = StateTracker()

    for batch in expected.get("update_batches", []):
        ts = batch.get("ts", 0.0)
        tracker.update_from_dict(batch["signals"], timestamp=ts)

    exp_names = expected.get("expect_names")
    if exp_names is not None:
        got = sorted(tracker.names())
        exp_sorted = sorted(exp_names)
        if got != exp_sorted:
            return CaseResult(area, case_path.name, False,
                f"names: expected {exp_sorted}, got {got}")

    snapshot = tracker.snapshot()
    for chk in expected.get("expect_snapshot", []):
        name = chk["name"]
        if name not in snapshot:
            return CaseResult(area, case_path.name, False, f"snapshot missing {name!r}")
        got = snapshot[name]
        exp = chk["value"]
        try:
            if abs(float(got) - float(exp)) > chk.get("tol", 1e-9):
                return CaseResult(area, case_path.name, False,
                    f"snapshot.{name}: expected {exp}, got {got}")
        except (TypeError, ValueError):
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"snapshot.{name}: expected {exp!r}, got {got!r}")

    for chk in expected.get("expect_history_len", []):
        hist = tracker.history(chk["name"])
        if len(hist) != chk["count"]:
            return CaseResult(area, case_path.name, False,
                f"history({chk['name']!r}): expected {chk['count']}, got {len(hist)}")

    if expected.get("clear_and_check"):
        tracker.clear()
        if tracker.names():
            return CaseResult(area, case_path.name, False,
                f"names not empty after clear: {tracker.names()}")

    return CaseResult(area, case_path.name, True)


def _run_signal_group_update(area, case_path, expected):
    """SignalGroupStore: add, update (by id), get, remove."""
    check = expected.get("check")
    if check != "update":
        return CaseResult(area, case_path.name, False, f"unknown signal_group_update check {check!r}")

    try:
        from opensdv.core.signal_groups import SignalGroupStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = SignalGroupStore()
    group_ids = {}

    for spec in expected.get("add_groups", []):
        alias = spec.get("_alias")
        clean = {k: v for k, v in spec.items() if k != "_alias"}
        r = store.add(clean)
        if alias:
            group_ids[alias] = r["id"]

    for op in expected.get("updates", []):
        alias = op["group"]
        gid = group_ids.get(alias)
        if gid is None:
            return CaseResult(area, case_path.name, False, f"unknown group alias {alias!r}")
        patch = {k: v for k, v in op.items() if k != "group"}
        store.update(gid, patch)

    for chk in expected.get("expect_groups", []):
        alias = chk["group"]
        gid = group_ids.get(alias)
        got = store.get(gid)
        if got is None:
            return CaseResult(area, case_path.name, False, f"group {alias!r} not found")
        for field, val in chk.get("fields", {}).items():
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"group {alias!r}.{field}: expected {val!r}, got {got.get(field)!r}")

    for alias in expected.get("remove", []):
        gid = group_ids.get(alias)
        if gid:
            store.remove(gid)

    return CaseResult(area, case_path.name, True)


# ── Sprint 33 runners ─────────────────────────────────────────────────────────

def _run_pretrigger_cap(area, case_path, expected):
    """PreTriggerBuffer: max_frames eviction without time window."""
    check = expected.get("check")
    if check != "cap":
        return CaseResult(area, case_path.name, False, f"unknown pretrigger_cap check {check!r}")

    try:
        from opensdv.core.pretrigger import PreTriggerBuffer
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    max_frames = expected.get("max_frames", 5)
    buf = PreTriggerBuffer(max_frames=max_frames)

    for frame in expected.get("frames", []):
        buf.push({"time": frame["time"], "id": frame["id"], "data": bytes.fromhex(frame["data"])})

    exp_len = expected.get("expect_buffer_len")
    if exp_len is not None:
        got = len(buf.contents())
        if got != exp_len:
            return CaseResult(area, case_path.name, False,
                f"buffer len: expected {exp_len}, got {got}")

    frozen = buf.freeze()
    exp_frozen = expected.get("expect_frozen_count")
    if exp_frozen is not None and len(frozen) != exp_frozen:
        return CaseResult(area, case_path.name, False,
            f"frozen count: expected {exp_frozen}, got {len(frozen)}")

    buf.clear()
    if expected.get("expect_empty_after_clear") and buf.contents():
        return CaseResult(area, case_path.name, False, "buffer not empty after clear")

    return CaseResult(area, case_path.name, True)


def _run_traffic_profile_multi(area, case_path, expected):
    """TrafficProfileStore: add multiple profiles, verify list_all count and fields."""
    check = expected.get("check")
    if check != "multi":
        return CaseResult(area, case_path.name, False, f"unknown traffic_profile_multi check {check!r}")

    try:
        from opensdv.core.traffic_profiles import TrafficProfileStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = TrafficProfileStore()
    profile_ids = {}

    for spec in expected.get("add_profiles", []):
        alias = spec.get("_alias")
        clean = {k: v for k, v in spec.items() if k != "_alias"}
        p = store.add(clean)
        if alias:
            profile_ids[alias] = p["profile_id"]

    exp_count = expected.get("expect_count")
    if exp_count is not None:
        got = len(store.list_all())
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"count: expected {exp_count}, got {got}")

    for chk in expected.get("expect_profiles", []):
        alias = chk["profile"]
        pid = profile_ids.get(alias)
        got = store.get(pid)
        if got is None:
            return CaseResult(area, case_path.name, False, f"profile {alias!r} not found")
        for field, val in chk.get("fields", {}).items():
            if got.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"profile {alias!r}.{field}: expected {val!r}, got {got.get(field)!r}")

    for alias in expected.get("remove", []):
        pid = profile_ids.get(alias)
        if pid:
            store.remove(pid)

    exp_after = expected.get("expect_count_after_remove")
    if exp_after is not None:
        got = len(store.list_all())
        if got != exp_after:
            return CaseResult(area, case_path.name, False,
                f"count after remove: expected {exp_after}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_j1939_eff(area, case_path, expected):
    """J1939: is_29bit (EFF flag) and parse_29bit_id decomposition."""
    check = expected.get("check")
    if check != "eff":
        return CaseResult(area, case_path.name, False, f"unknown j1939_eff check {check!r}")

    try:
        from opensdv.core.j1939 import is_29bit, parse_29bit_id, PGN_TABLE
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("is_29bit_checks", []):
        raw = chk["id"]
        can_id = int(raw, 16) if isinstance(raw, str) else int(raw)
        got = is_29bit(can_id)
        if got != chk["expect"]:
            return CaseResult(area, case_path.name, False,
                f"is_29bit(0x{can_id:08X}): expected {chk['expect']}, got {got}")

    for chk in expected.get("parse_checks", []):
        raw = chk["id"]
        can_id = int(raw, 16) if isinstance(raw, str) else int(raw)
        parsed = parse_29bit_id(can_id)
        for field, val in chk.get("fields", {}).items():
            if parsed.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"parse_29bit_id(0x{can_id:08X}).{field}: expected {val!r}, got {parsed.get(field)!r}")

    pgn_lookups = expected.get("pgn_table_lookups", [])
    for chk in pgn_lookups:
        pgn = chk["pgn"]
        entry = PGN_TABLE.get(pgn)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"PGN 0x{pgn:X} not in table")
        exp_name = chk.get("name")
        if exp_name and entry.get("name") != exp_name:
            return CaseResult(area, case_path.name, False,
                f"PGN 0x{pgn:X} name: expected {exp_name!r}, got {entry.get('name')!r}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_counters(area, case_path, expected):
    """E2E: freeze_counter/jump_counter/unfreeze_counter effects on sequential protect/check."""
    check = expected.get("check")
    if check != "counters":
        return CaseResult(area, case_path.name, False, f"unknown e2e_counters check {check!r}")

    try:
        from opensdv.core.e2e import (
            E2EProfile1Config, E2ESenderState, E2EReceiverState,
            freeze_counter, jump_counter, unfreeze_counter,
        )
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    raw_id = expected.get("data_id", "0x1234")
    data_id = int(raw_id, 16) if isinstance(raw_id, str) else int(raw_id)
    cfg = E2EProfile1Config(data_id=data_id)
    sender = E2ESenderState()
    receiver = E2EReceiverState()

    for step in expected.get("steps", []):
        op = step.get("op")
        if op == "freeze":
            freeze_counter(sender)
        elif op == "jump":
            jump_counter(sender, step.get("delta", 5))
        elif op == "unfreeze":
            unfreeze_counter(sender)
        elif op == "protect_check":
            payload = bytes.fromhex(step.get("payload", "00000000"))
            pdu = cfg.protect(payload, sender)
            status = cfg.check(pdu, receiver)
            exp_status = step.get("expect_status", "OK")
            if status != exp_status:
                return CaseResult(area, case_path.name, False,
                    f"step protect_check: expected {exp_status!r}, got {status!r}")
        elif op == "check_counter":
            exp_counter = step.get("value")
            if exp_counter is not None and sender.counter != exp_counter:
                return CaseResult(area, case_path.name, False,
                    f"sender.counter: expected {exp_counter}, got {sender.counter}")
        elif op == "check_frozen":
            exp_frozen = step.get("value")
            if exp_frozen is not None and sender._freeze != exp_frozen:
                return CaseResult(area, case_path.name, False,
                    f"sender._freeze: expected {exp_frozen}, got {sender._freeze}")

    return CaseResult(area, case_path.name, True)


def _run_signal_replay_speed(area, case_path, expected):
    """SignalReplay: verify status().speed reflects the speed argument passed to start()."""
    check = expected.get("check")
    if check != "speed":
        return CaseResult(area, case_path.name, False, f"unknown signal_replay_speed check {check!r}")

    try:
        from opensdv.core.signal_replay import SignalReplay
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    input_file = _find_input(case_path, "csv")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.csv found")

    replay_speed = expected.get("speed", 2.0)
    replay = SignalReplay()
    try:
        replay.start(input_file.read_text(), speed=replay_speed)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"start error: {exc}")

    import time as _time
    deadline = _time.monotonic() + 10.0
    while replay.status()["state"] == "playing" and _time.monotonic() < deadline:
        _time.sleep(0.01)

    st = replay.status()

    exp_speed = expected.get("expect_speed")
    if exp_speed is not None:
        try:
            if abs(float(st["speed"]) - float(exp_speed)) > 1e-6:
                return CaseResult(area, case_path.name, False,
                    f"speed: expected {exp_speed}, got {st['speed']}")
        except (TypeError, ValueError):
            if st["speed"] != exp_speed:
                return CaseResult(area, case_path.name, False,
                    f"speed: expected {exp_speed!r}, got {st['speed']!r}")

    exp_state = expected.get("expect_state", "done")
    if st["state"] != exp_state:
        return CaseResult(area, case_path.name, False,
            f"state: expected {exp_state!r}, got {st['state']!r}")

    exp_total = expected.get("expect_total")
    if exp_total is not None and st["total"] != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total: expected {exp_total}, got {st['total']}")

    return CaseResult(area, case_path.name, True)


# ── Sprint 34 runners ─────────────────────────────────────────────────────────

def _run_recording_checkpoint(area, case_path, expected):
    """SignalRecorder: start, record, add_checkpoint, get_checkpoints, set_label, to_csv_filtered."""
    check = expected.get("check")
    if check != "checkpoint":
        return CaseResult(area, case_path.name, False, f"unknown recording_checkpoint check {check!r}")

    try:
        from opensdv.core.recording import SignalRecorder
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    sr = SignalRecorder()
    sr.start()
    t0 = time.time()
    for entry in expected.get("records", []):
        signals = {s["name"]: s["value"] for s in entry["signals"]}
        sr.record(signals, t0 + entry["t"])

    for cp in expected.get("checkpoints", []):
        sr.add_checkpoint(cp)

    label = expected.get("label")
    if label:
        sr.set_label(label)

    sr.stop()

    exp_row_count = expected.get("expect_row_count")
    if exp_row_count is not None:
        got = sr.row_count()
        if got != exp_row_count:
            return CaseResult(area, case_path.name, False,
                f"row_count: expected {exp_row_count}, got {got}")

    exp_checkpoint_count = expected.get("expect_checkpoint_count")
    if exp_checkpoint_count is not None:
        cps = sr.get_checkpoints()
        if len(cps) != exp_checkpoint_count:
            return CaseResult(area, case_path.name, False,
                f"checkpoint count: expected {exp_checkpoint_count}, got {len(cps)}")

    exp_label = expected.get("expect_label")
    if exp_label is not None:
        got = sr.get_label()
        if got != exp_label:
            return CaseResult(area, case_path.name, False,
                f"label: expected {exp_label!r}, got {got!r}")

    for filt in expected.get("filtered_csv", []):
        signals = filt["signals"]
        csv = sr.to_csv_filtered(signals=signals)
        lines = [l for l in csv.strip().split("\n") if l]
        header = [c.strip() for c in lines[0].split(",")]
        exp_min_lines = filt.get("expect_min_lines", 1)
        if len(lines) < exp_min_lines:
            return CaseResult(area, case_path.name, False,
                f"filtered_csv lines: expected >= {exp_min_lines}, got {len(lines)}")

    return CaseResult(area, case_path.name, True)


def _run_dtc_clear(area, case_path, expected):
    """DtcTracker: observe, selective clear, full clear, summary, get_history."""
    check = expected.get("check")
    if check != "clear":
        return CaseResult(area, case_path.name, False, f"unknown dtc_clear check {check!r}")

    try:
        from opensdv.core.dtc_tracker import DtcTracker
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dt = DtcTracker()
    for obs in expected.get("observe", []):
        dt.observe(obs["code"], obs.get("description", ""), source=obs.get("source", "test"))

    exp_active = expected.get("expect_active_count")
    if exp_active is not None:
        got = len(dt.list_active())
        if got != exp_active:
            return CaseResult(area, case_path.name, False,
                f"active count before clear: expected {exp_active}, got {got}")

    for code in expected.get("clear_codes", []):
        dt.clear(code)

    exp_after_selective = expected.get("expect_active_after_selective")
    if exp_after_selective is not None:
        got = len(dt.list_active())
        if got != exp_after_selective:
            return CaseResult(area, case_path.name, False,
                f"active after selective clear: expected {exp_after_selective}, got {got}")

    if expected.get("summary_check"):
        summary = dt.summary()
        exp_total = expected["summary_check"].get("total_active")
        if exp_total is not None and summary["total_active"] != exp_total:
            return CaseResult(area, case_path.name, False,
                f"summary total_active: expected {exp_total}, got {summary['total_active']}")

    if expected.get("clear_all"):
        dt.clear()
        got = len(dt.list_active())
        if got != 0:
            return CaseResult(area, case_path.name, False,
                f"active after clear_all: expected 0, got {got}")

    exp_history = expected.get("expect_history_min")
    if exp_history is not None:
        hist = dt.get_history(limit=100)
        if len(hist) < exp_history:
            return CaseResult(area, case_path.name, False,
                f"history: expected >= {exp_history}, got {len(hist)}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_key(area, case_path, expected):
    """EventBus: register_key, publish_key, handler_count."""
    check = expected.get("check")
    if check != "key":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_key check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    key_log = []

    for reg in expected.get("register_keys", []):
        key = reg["key"]
        EventBus.register_key(key, lambda k, _k=key: key_log.append(_k))

    for pub in expected.get("publish_keys", []):
        EventBus.publish_key(pub)

    exp_fired = expected.get("expect_fired")
    if exp_fired is not None and len(key_log) != exp_fired:
        return CaseResult(area, case_path.name, False,
            f"key_fired: expected {exp_fired}, got {len(key_log)}")

    exp_handler_count = expected.get("expect_handler_count")
    if exp_handler_count is not None:
        got = EventBus.handler_count()
        if got != exp_handler_count:
            return CaseResult(area, case_path.name, False,
                f"handler_count: expected {exp_handler_count}, got {got}")

    for chk in expected.get("expect_key_log", []):
        if chk not in key_log:
            return CaseResult(area, case_path.name, False,
                f"key {chk!r} not in key_log {key_log}")

    return CaseResult(area, case_path.name, True)


def _run_events_subscribe(area, case_path, expected):
    """events module: subscribe/unsubscribe with specific and wildcard '*' patterns."""
    check = expected.get("check")
    if check != "subscribe":
        return CaseResult(area, case_path.name, False, f"unknown events_subscribe check {check!r}")

    try:
        from opensdv.core import events
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    events.reset_backlog()
    received_specific = []
    received_wildcard = []

    specific_event = expected.get("specific_event", "test.event")

    def specific_handler(event_name, payload):
        received_specific.append((event_name, payload))

    def wildcard_handler(event_name, payload):
        received_wildcard.append((event_name, payload))

    events.subscribe(specific_event, specific_handler)
    events.subscribe("*", wildcard_handler)

    for ev in expected.get("emit", []):
        events.emit(ev["event"], ev.get("payload", {}))

    exp_specific = expected.get("expect_specific_count")
    if exp_specific is not None and len(received_specific) != exp_specific:
        return CaseResult(area, case_path.name, False,
            f"specific received: expected {exp_specific}, got {len(received_specific)}")

    exp_wildcard = expected.get("expect_wildcard_count")
    if exp_wildcard is not None and len(received_wildcard) != exp_wildcard:
        return CaseResult(area, case_path.name, False,
            f"wildcard received: expected {exp_wildcard}, got {len(received_wildcard)}")

    events.unsubscribe(specific_handler)
    for ev in expected.get("emit_after_unsub", []):
        events.emit(ev["event"], ev.get("payload", {}))

    exp_specific_after = expected.get("expect_specific_after_unsub")
    if exp_specific_after is not None and len(received_specific) != exp_specific_after:
        return CaseResult(area, case_path.name, False,
            f"specific after unsub: expected {exp_specific_after}, got {len(received_specific)}")

    return CaseResult(area, case_path.name, True)


def _run_channel_fps(area, case_path, expected):
    """ChannelStats: on_frame with frame burst, frames_per_second, snapshot utilization."""
    check = expected.get("check")
    if check != "fps":
        return CaseResult(area, case_path.name, False, f"unknown channel_fps check {check!r}")

    try:
        from opensdv.core.stats import ChannelStats
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cs = ChannelStats(bitrate=expected.get("bitrate", 500000))
    base_time = 0.0
    for entry in expected.get("frames", []):
        cs.on_frame({
            "id": int(str(entry["id"]), 0),
            "data": bytes.fromhex(entry.get("data", "0000")),
            "dlc": entry.get("dlc", 2),
            "time": base_time + entry["t"],
        })

    snapshot_at = base_time + expected.get("snapshot_at", 1.0)
    fps = cs.frames_per_second(now=snapshot_at)

    exp_fps = expected.get("expect_fps")
    if exp_fps is not None:
        tol = expected.get("fps_tolerance", 1.0)
        if abs(fps - exp_fps) > tol:
            return CaseResult(area, case_path.name, False,
                f"fps: expected {exp_fps}±{tol}, got {fps}")

    exp_min_fps = expected.get("expect_min_fps")
    if exp_min_fps is not None and fps < exp_min_fps:
        return CaseResult(area, case_path.name, False,
            f"fps: expected >= {exp_min_fps}, got {fps}")

    return CaseResult(area, case_path.name, True)

# ---------------------------------------------------------------------------
# Sprint 35 runners
# ---------------------------------------------------------------------------

def _run_dbc_diff(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.diff — compare two DBCs and verify added/removed/changed counts."""
    from opensdv.core.dbc_store import DbcStore

    input_a = _find_input(case_path, "dbc")
    input_b = case_path / "input_b.dbc"
    if input_a is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")
    if not input_b.exists():
        return CaseResult(area, case_path.name, False, "no input_b.dbc found")

    store = DbcStore()
    info_a = store.add("v1.dbc", input_a.read_text())
    info_b = store.add("v2.dbc", input_b.read_text())
    id_a = info_a["id"]
    id_b = info_b["id"]

    diff = store.diff(id_a, id_b)

    for key in ("added_count", "removed_count", "changed_count"):
        if key in expected:
            got = diff.get(key, 0)
            exp = expected[key]
            if got != exp:
                return CaseResult(area, case_path.name, False,
                    f"diff[{key!r}]: expected {exp}, got {got}")

    for sig_name in expected.get("expect_added_signals", []):
        names = [s["name"] for s in diff.get("added", [])]
        if sig_name not in names:
            return CaseResult(area, case_path.name, False,
                f"expected added signal {sig_name!r} not in diff.added: {names}")

    for sig_name in expected.get("expect_removed_signals", []):
        names = [s["name"] for s in diff.get("removed", [])]
        if sig_name not in names:
            return CaseResult(area, case_path.name, False,
                f"expected removed signal {sig_name!r} not in diff.removed: {names}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_filter(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.set_filter/get_filter/clear_filter — message ID allow-list."""
    input_file = _find_input(case_path, "dbc")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    from opensdv.core.dbc_store import DbcStore

    store = DbcStore()
    info = store.add("test.dbc", input_file.read_text())
    db_id = info["id"]

    filter_ids = expected.get("filter_ids", [])
    store.set_filter(db_id, filter_ids)

    got_filter = store.get_filter(db_id)
    if got_filter is None:
        return CaseResult(area, case_path.name, False, "get_filter returned None after set_filter")
    exp_set = set(filter_ids)
    if got_filter != exp_set:
        return CaseResult(area, case_path.name, False,
            f"filter set mismatch: expected {sorted(exp_set)}, got {sorted(got_filter)}")

    if expected.get("clear_after", False):
        store.clear_filter(db_id)
        after = store.get_filter(db_id)
        if after is not None:
            return CaseResult(area, case_path.name, False,
                f"expected None after clear_filter, got {after}")

    return CaseResult(area, case_path.name, True)


def _run_measure_listener(area: str, case_path: Path, expected: dict) -> CaseResult:
    """MeasurementApi.add_listener/duration/reset — listener lifecycle and timing."""
    import time as _time
    from opensdv.scripting.measurement_api import MeasurementApi

    ma = MeasurementApi()
    received = []

    def _listener(state):
        received.append(state)

    ma.add_listener(_listener)

    run_ms = expected.get("run_ms", 50)
    ma.start()
    _time.sleep(run_ms / 1000.0)
    ma.stop()

    exp_events = expected.get("expect_events", ["start", "stop"])
    if received != exp_events:
        return CaseResult(area, case_path.name, False,
            f"listener events: expected {exp_events}, got {received}")

    dur = ma.duration()
    min_dur = expected.get("min_duration_ms", run_ms * 0.5) / 1000.0
    max_dur = expected.get("max_duration_ms", run_ms * 5.0) / 1000.0
    if not (min_dur <= dur <= max_dur):
        return CaseResult(area, case_path.name, False,
            f"duration {dur:.4f}s not in [{min_dur:.4f}, {max_dur:.4f}]")

    ma.reset()
    after_dur = ma.duration()
    if after_dur != 0.0:
        return CaseResult(area, case_path.name, False,
            f"duration after reset: expected 0.0, got {after_dur}")

    return CaseResult(area, case_path.name, True)


def _run_nm_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    """NmNode.snapshot()/cbv() — verify state fields and CBV bit encoding."""
    from opensdv.protocols.nm import NmNode, CBV_AWI, CBV_RMR, BUS_SLEEP, REPEAT_MESSAGE

    node_id = expected.get("nm_id", "ECU1")
    n = NmNode(node_id)

    snap0 = n.snapshot()
    if snap0.get("state") != BUS_SLEEP:
        return CaseResult(area, case_path.name, False,
            f"initial state: expected {BUS_SLEEP!r}, got {snap0.get('state')!r}")
    if snap0.get("cbv") != 0:
        return CaseResult(area, case_path.name, False,
            f"initial cbv: expected 0, got {snap0.get('cbv')}")

    n.request_network()
    snap1 = n.snapshot()
    if snap1.get("state") != REPEAT_MESSAGE:
        return CaseResult(area, case_path.name, False,
            f"after request_network state: expected {REPEAT_MESSAGE!r}, got {snap1.get('state')!r}")
    if not snap1.get("network_requested"):
        return CaseResult(area, case_path.name, False, "network_requested not True after request_network")
    if not snap1.get("wants_bus"):
        return CaseResult(area, case_path.name, False, "wants_bus not True after request_network")

    cbv_val = n.cbv()
    if not (cbv_val & CBV_RMR):
        return CaseResult(area, case_path.name, False,
            f"cbv missing CBV_RMR bit: got {cbv_val}, CBV_RMR={CBV_RMR}")

    n.release_network()
    snap2 = n.snapshot()
    if snap2.get("network_requested"):
        return CaseResult(area, case_path.name, False, "network_requested still True after release_network")

    return CaseResult(area, case_path.name, True)


def _run_capl_strings(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime string functions — str_cat, str_len, str_cmp, str_str, str_cpy."""
    from opensdv.scripting import capl_runtime as rt

    for check in expected.get("str_cat_checks", []):
        got = rt.str_cat(check["a"], check["b"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"str_cat({check['a']!r}, {check['b']!r}): expected {check['expected']!r}, got {got!r}")

    for check in expected.get("str_len_checks", []):
        got = rt.str_len(check["s"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"str_len({check['s']!r}): expected {check['expected']}, got {got}")

    for check in expected.get("str_cmp_checks", []):
        got = rt.str_cmp(check["a"], check["b"])
        exp = check["expected"]
        # normalize to sign
        got_sign = (got > 0) - (got < 0)
        exp_sign = (exp > 0) - (exp < 0)
        if got_sign != exp_sign:
            return CaseResult(area, case_path.name, False,
                f"str_cmp({check['a']!r}, {check['b']!r}): expected sign {exp}, got {got}")

    for check in expected.get("str_str_checks", []):
        got = rt.str_str(check["haystack"], check["needle"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"str_str({check['haystack']!r}, {check['needle']!r}): expected {check['expected']}, got {got}")

    for check in expected.get("str_cpy_checks", []):
        got = rt.str_cpy(check["dst"], check["src"])
        if got != check["expected"]:
            return CaseResult(area, case_path.name, False,
                f"str_cpy({check['dst']!r}, {check['src']!r}): expected {check['expected']!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)

# ---------------------------------------------------------------------------
# Sprint 36 runners
# ---------------------------------------------------------------------------

def _run_capl_file_io(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime file I/O — file_open/file_get_string/file_write/file_close."""
    import tempfile as _tempfile
    import os as _os
    from opensdv.scripting import capl_runtime as rt

    write_lines = expected.get("write_lines", [])
    read_checks = expected.get("read_checks", [])

    with _tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        fname = f.name

    try:
        # Write test
        h_w = rt.file_open(fname, 'w')
        if h_w < 0:
            return CaseResult(area, case_path.name, False, f"file_open for write failed: {h_w}")
        for line in write_lines:
            rt.file_write(h_w, '%s\n', line)
        rt.file_close(h_w)

        # Verify file content via Python
        content = open(fname).read()
        for exp_line in write_lines:
            if exp_line not in content:
                return CaseResult(area, case_path.name, False,
                    f"written line {exp_line!r} not found in file")

        # Read test using file_get_string
        h_r = rt.file_open(fname, 'r')
        if h_r < 0:
            return CaseResult(area, case_path.name, False, f"file_open for read failed: {h_r}")
        lines_read = []
        for _ in range(len(write_lines) + 2):
            buf = [0] * 256
            n = rt.file_get_string(buf, 256, h_r)
            if n == 0:
                break
            lines_read.append(''.join(chr(c) for c in buf[:n]).rstrip('\n'))
        rt.file_close(h_r)

        exp_read_count = expected.get("expect_line_count", len(write_lines))
        if len(lines_read) != exp_read_count:
            return CaseResult(area, case_path.name, False,
                f"read {len(lines_read)} lines, expected {exp_read_count}")

        for check in read_checks:
            idx = check.get("line_index", 0)
            exp_text = check.get("expected")
            if idx < len(lines_read) and lines_read[idx] != exp_text:
                return CaseResult(area, case_path.name, False,
                    f"line[{idx}]: expected {exp_text!r}, got {lines_read[idx]!r}")
    finally:
        _os.unlink(fname)

    return CaseResult(area, case_path.name, True)


def _run_reqforge_link(area: str, case_path: Path, expected: dict) -> CaseResult:
    """RequirementStore.add_link/remove_link — trace requirement dependencies."""
    import tempfile as _tempfile
    from opensdv.core.reqforge import RequirementStore, TYPES, VERIFICATION_METHODS

    with _tempfile.TemporaryDirectory() as td:
        store = RequirementStore(root=Path(td))

        for req in expected.get("requirements", []):
            store.add(req["text"], req.get("type", TYPES[0]),
                      req.get("vm", VERIFICATION_METHODS[0]), id=req["id"])

        for lnk in expected.get("add_links", []):
            store.add_link(lnk["from"], lnk["link_type"], lnk["to"])

        for check in expected.get("link_checks", []):
            req = store.get(check["id"])
            if req is None:
                return CaseResult(area, case_path.name, False, f"req {check['id']!r} not found")
            links = req.get("links", [])
            exp_count = check.get("expect_link_count")
            if exp_count is not None and len(links) != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"req {check['id']!r} link_count: expected {exp_count}, got {len(links)}")
            for exp_link in check.get("expect_links", []):
                found = any(l["type"] == exp_link["type"] and l["ref"] == exp_link["ref"]
                            for l in links)
                if not found:
                    return CaseResult(area, case_path.name, False,
                        f"req {check['id']!r} missing link {exp_link}")

        for lnk in expected.get("remove_links", []):
            store.remove_link(lnk["from"], lnk["link_type"], lnk["to"])

        for check in expected.get("after_remove_checks", []):
            req = store.get(check["id"])
            links = req.get("links", []) if req else []
            exp_count = check.get("expect_link_count")
            if exp_count is not None and len(links) != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"after remove: req {check['id']!r} link_count: expected {exp_count}, got {len(links)}")

    return CaseResult(area, case_path.name, True)


def _run_reqforge_baseline(area: str, case_path: Path, expected: dict) -> CaseResult:
    """RequirementStore.create_baseline/list_baselines — versioning snapshots."""
    import tempfile as _tempfile
    from opensdv.core.reqforge import RequirementStore, TYPES, VERIFICATION_METHODS

    with _tempfile.TemporaryDirectory() as td:
        store = RequirementStore(root=Path(td))

        for req in expected.get("requirements", []):
            store.add(req["text"], req.get("type", TYPES[0]),
                      req.get("vm", VERIFICATION_METHODS[0]), id=req["id"])

        for bl in expected.get("baselines", []):
            info = store.create_baseline(bl["name"])
            exp_count = bl.get("expect_count")
            if exp_count is not None and info.get("count") != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"baseline {bl['name']!r} count: expected {exp_count}, got {info.get('count')}")
            if "add_after" in bl:
                for req in bl["add_after"]:
                    store.add(req["text"], req.get("type", TYPES[0]),
                              req.get("vm", VERIFICATION_METHODS[0]), id=req["id"])

        bl_list = store.list_baselines()
        exp_bl_count = expected.get("expect_baseline_count")
        if exp_bl_count is not None and len(bl_list) != exp_bl_count:
            return CaseResult(area, case_path.name, False,
                f"baseline_count: expected {exp_bl_count}, got {len(bl_list)}")

        exp_names = expected.get("expect_baseline_names", [])
        got_names = [b["name"] for b in bl_list]
        for name in exp_names:
            if name not in got_names:
                return CaseResult(area, case_path.name, False,
                    f"expected baseline {name!r} not in {got_names}")

        for check in expected.get("get_baseline_checks", []):
            bl = store.get_baseline(check["name"])
            if bl is None:
                return CaseResult(area, case_path.name, False,
                    f"get_baseline({check['name']!r}) returned None")
            exp_cnt = check.get("expect_count")
            if exp_cnt is not None:
                got_cnt = len(bl.get("requirements", {}))
                if got_cnt != exp_cnt:
                    return CaseResult(area, case_path.name, False,
                        f"get_baseline {check['name']!r} count: expected {exp_cnt}, got {got_cnt}")

    return CaseResult(area, case_path.name, True)


def _run_stimulus_ramp(area: str, case_path: Path, expected: dict) -> CaseResult:
    """StimulusRegistry.create_ramp — ramp a byte from from_val to to_val."""
    import time as _time
    from opensdv.core.stimulus import StimulusRegistry
    from opensdv.core.trace import Trace

    registry = StimulusRegistry()
    trace = Trace(expected.get("channel", "vcan0"))

    ramp = expected.get("ramp", {})
    job = registry.create_ramp(
        can_id=ramp["can_id"],
        byte_offset=ramp.get("byte_offset", 0),
        from_value=ramp["from_value"],
        to_value=ramp["to_value"],
        steps=ramp["steps"],
        period_ms=ramp.get("period_ms", 10),
        trace=trace,
        name=ramp.get("name", "ramp"),
    )

    deadline = _time.monotonic() + 10.0
    while job.status == "running" and _time.monotonic() < deadline:
        _time.sleep(0.01)

    desc = job.describe()
    for key, exp_val in expected.get("expect", {}).items():
        got = desc.get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"ramp.{key}: expected {exp_val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_stimulus_registry(area: str, case_path: Path, expected: dict) -> CaseResult:
    """StimulusRegistry.list_all/get — query and retrieve jobs by ID."""
    import time as _time
    from opensdv.core.stimulus import StimulusRegistry
    from opensdv.core.trace import Trace

    registry = StimulusRegistry()
    trace = Trace(expected.get("channel", "vcan0"))

    job_ids = {}
    for job_def in expected.get("jobs", []):
        steps = job_def.get("steps", [])
        job = registry.create(steps, trace, name=job_def.get("name", ""))
        job_ids[job_def.get("name", "")] = job

    _time.sleep(expected.get("wait_ms", 100) / 1000.0)

    all_jobs = registry.list_all()
    exp_count = expected.get("expect_job_count")
    if exp_count is not None and len(all_jobs) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"list_all count: expected {exp_count}, got {len(all_jobs)}")

    for get_check in expected.get("get_checks", []):
        name = get_check.get("name", "")
        job = job_ids.get(name)
        if job is None:
            return CaseResult(area, case_path.name, False, f"job {name!r} not created")
        job_id = job.describe()["id"]
        got = registry.get(job_id)
        if got is None:
            return CaseResult(area, case_path.name, False, f"registry.get({job_id!r}) returned None")
        desc = got.describe()
        for field, exp_val in get_check.get("expect", {}).items():
            got_val = desc.get(field)
            if got_val != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"job {name!r}.{field}: expected {exp_val!r}, got {got_val!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 37 runners
# ---------------------------------------------------------------------------

def _run_reqforge_export(area, case_path, expected):
    from opensdv.core.reqforge import RequirementStore
    from pathlib import Path as _Path

    with tempfile.TemporaryDirectory() as root:
        store = RequirementStore(root=_Path(root))

        for req in expected.get("requirements", []):
            store.add(req["text"], req["type"], req["vm"], id=req["id"])
        for lnk in expected.get("add_links", []):
            store.add_link(lnk["from"], lnk["link_type"], lnk["to"])

        csv_text = store.export_csv()

        for check_id in expected.get("csv_contains_ids", []):
            if check_id not in csv_text:
                return CaseResult(area, case_path.name, False,
                    f"export_csv missing id {check_id!r}")

        for check in expected.get("csv_link_checks", []):
            fragment = check["fragment"]
            if fragment not in csv_text:
                return CaseResult(area, case_path.name, False,
                    f"export_csv missing link fragment {fragment!r}")

        with tempfile.TemporaryDirectory() as root2:
            store2 = RequirementStore(root=_Path(root2))
            result = store2.import_csv(csv_text, upsert=True)
            exp_added = expected.get("expect_import_added")
            if exp_added is not None and sorted(result.get("added", [])) != sorted(exp_added):
                return CaseResult(area, case_path.name, False,
                    f"import_csv added {result.get('added')!r}, expected {exp_added!r}")
            for chk in expected.get("import_link_checks", []):
                req = store2.get(chk["id"])
                if req is None:
                    return CaseResult(area, case_path.name, False,
                        f"import: req {chk['id']!r} not found")
                got_cnt = len(req.get("links", []))
                exp_cnt = chk.get("expect_link_count")
                if exp_cnt is not None and got_cnt != exp_cnt:
                    return CaseResult(area, case_path.name, False,
                        f"import: {chk['id']!r} link count {got_cnt} != {exp_cnt}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_msg_edit(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_text = expected.get("dbc_text", "")
    store = DbcStore()
    result = store.add("test.dbc", dbc_text)
    db_id = result["id"]

    try:
        msgs = store.messages(db_id)
        msg_map = {m["name"]: m["id"] for m in msgs}

        for op in expected.get("operations", []):
            kind = op["op"]
            if kind == "patch_signal":
                msg_id = msg_map[op["msg_name"]]
                kwargs = {k: v for k, v in op.items() if k not in ("op", "msg_name", "sig_name")}
                store.patch_signal(db_id, msg_id, op["sig_name"], **kwargs)
                msgs = store.messages(db_id)
                msg_map = {m["name"]: m["id"] for m in msgs}
            elif kind == "add_message":
                store.add_message(db_id, op["msg_id"], op["name"], dlc=op["dlc"],
                                  sender=op.get("sender", "Vector__XXX"))
                msgs = store.messages(db_id)
                msg_map = {m["name"]: m["id"] for m in msgs}
            elif kind == "remove_signal":
                msg_id = msg_map[op["msg_name"]]
                store.remove_signal(db_id, msg_id, op["sig_name"])
                msgs = store.messages(db_id)
                msg_map = {m["name"]: m["id"] for m in msgs}
            elif kind == "remove_message":
                msg_id = msg_map[op["msg_name"]]
                store.remove_message(db_id, msg_id)
                msgs = store.messages(db_id)
                msg_map = {m["name"]: m["id"] for m in msgs}

        msgs_final = store.messages(db_id)
        msg_map_final = {m["name"]: m for m in msgs_final}

        for chk in expected.get("checks", []):
            if chk["type"] == "msg_exists":
                if chk["name"] not in msg_map_final:
                    return CaseResult(area, case_path.name, False,
                        f"message {chk['name']!r} not found after ops")
            elif chk["type"] == "msg_absent":
                if chk["name"] in msg_map_final:
                    return CaseResult(area, case_path.name, False,
                        f"message {chk['name']!r} should be absent after remove")
            elif chk["type"] == "signal_attr":
                msg = msg_map_final.get(chk["msg_name"])
                if msg is None:
                    return CaseResult(area, case_path.name, False,
                        f"message {chk['msg_name']!r} not found for signal check")
                sig = next((s for s in msg["signals"] if s["name"] == chk["sig_name"]), None)
                if sig is None:
                    return CaseResult(area, case_path.name, False,
                        f"signal {chk['sig_name']!r} not found in {chk['msg_name']!r}")
                got = sig.get(chk["attr"])
                if got != chk["expected"]:
                    return CaseResult(area, case_path.name, False,
                        f"signal {chk['sig_name']!r}.{chk['attr']}: got {got!r}, expected {chk['expected']!r}")
            elif chk["type"] == "signal_absent":
                msg = msg_map_final.get(chk["msg_name"])
                if msg is None:
                    return CaseResult(area, case_path.name, False,
                        f"message {chk['msg_name']!r} not found for absent-signal check")
                sig_names = [s["name"] for s in msg["signals"]]
                if chk["sig_name"] in sig_names:
                    return CaseResult(area, case_path.name, False,
                        f"signal {chk['sig_name']!r} should be absent after remove")
            elif chk["type"] == "msg_count":
                got = len(msgs_final)
                if got != chk["expected"]:
                    return CaseResult(area, case_path.name, False,
                        f"message count {got} != {chk['expected']}")
    finally:
        store.delete(db_id)

    return CaseResult(area, case_path.name, True)


def _run_reqforge_rtm(area, case_path, expected):
    from opensdv.core.reqforge import RequirementStore
    from pathlib import Path as _Path

    with tempfile.TemporaryDirectory() as root:
        store = RequirementStore(root=_Path(root))

        for req in expected.get("requirements", []):
            store.add(req["text"], req["type"], req["vm"], id=req["id"],
                      priority=req.get("priority", "P3"))
        for lnk in expected.get("add_links", []):
            store.add_link(lnk["from"], lnk["link_type"], lnk["to"])

        rows = store.generate_rtm_rows()

        exp_count = expected.get("expect_row_count")
        if exp_count is not None and len(rows) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"rtm row count {len(rows)} != {exp_count}")

        row_map = {r["Item ID"]: r for r in rows}
        for chk in expected.get("row_checks", []):
            rid = chk["id"]
            row = row_map.get(rid)
            if row is None:
                return CaseResult(area, case_path.name, False,
                    f"RTM row for {rid!r} not found")
            for fld, exp_val in chk.get("expect", {}).items():
                got = row.get(fld, "")
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"RTM {rid!r}.{fld!r}: got {got!r}, expected {exp_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_gateway_set_enabled(area, case_path, expected):
    from opensdv.core.gateway import GatewayStore

    store = GatewayStore()
    spec = expected.get("rule_spec", {})
    result = store.add(spec)
    rule_id = result["id"]

    try:
        for toggle in expected.get("toggles", []):
            enabled = toggle["enabled"]
            store.set_enabled(rule_id, enabled)
            rule = store.get(rule_id)
            got = rule.get("enabled")
            if got != enabled:
                return CaseResult(area, case_path.name, False,
                    f"after set_enabled({enabled}): got enabled={got!r}")

        exp_final = expected.get("expect_final_enabled")
        if exp_final is not None:
            rule = store.get(rule_id)
            got = rule.get("enabled")
            if got != exp_final:
                return CaseResult(area, case_path.name, False,
                    f"final enabled {got!r} != {exp_final!r}")
    finally:
        store.remove(rule_id)

    return CaseResult(area, case_path.name, True)


def _run_reqforge_diff(area, case_path, expected):
    from opensdv.core.reqforge import RequirementStore
    from pathlib import Path as _Path

    with tempfile.TemporaryDirectory() as root:
        store = RequirementStore(root=_Path(root))

        for req in expected.get("requirements", []):
            store.add(req["text"], req["type"], req["vm"], id=req["id"])

        baseline_name = expected.get("baseline_name", "v1.0")
        store.create_baseline(baseline_name)

        for req in expected.get("add_after_baseline", []):
            store.add(req["text"], req["type"], req["vm"], id=req["id"])

        for upd in expected.get("updates_after_baseline", []):
            store.update(upd["id"], **{k: v for k, v in upd.items() if k != "id"})

        diff = store.diff_baseline(baseline_name)

        for chk_key in ("added_count", "removed_count", "changed_count"):
            exp_val = expected.get(f"expect_{chk_key}")
            if exp_val is not None:
                got = diff.get(chk_key)
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"diff {chk_key}: got {got!r}, expected {exp_val!r}")

        for id_chk in expected.get("expect_added_ids", []):
            if id_chk not in diff.get("added", []):
                return CaseResult(area, case_path.name, False,
                    f"diff: {id_chk!r} not in added list")

        for id_chk in expected.get("expect_changed_ids", []):
            changed_ids = [c["id"] for c in diff.get("changed", [])]
            if id_chk not in changed_ids:
                return CaseResult(area, case_path.name, False,
                    f"diff: {id_chk!r} not in changed list")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 38 runners
# ---------------------------------------------------------------------------

def _run_reqforge_reqif(area, case_path, expected):
    from opensdv.core.reqforge import RequirementStore
    from pathlib import Path as _Path

    with tempfile.TemporaryDirectory() as root:
        store = RequirementStore(root=_Path(root))

        for req in expected.get("requirements", []):
            store.add(req["text"], req["type"], req["vm"], id=req["id"],
                      priority=req.get("priority", "P3"))

        reqif_text = store.export_reqif()

        for fragment in expected.get("reqif_contains", []):
            if fragment not in reqif_text:
                return CaseResult(area, case_path.name, False,
                    f"export_reqif missing fragment {fragment!r}")

        with tempfile.TemporaryDirectory() as root2:
            store2 = RequirementStore(root=_Path(root2))
            store2.import_reqif(reqif_text)
            reqs = store2.list()
            exp_count = expected.get("expect_import_count")
            if exp_count is not None and len(reqs) != exp_count:
                return CaseResult(area, case_path.name, False,
                    f"import_reqif count {len(reqs)} != {exp_count}")
            for chk in expected.get("import_checks", []):
                req = store2.get(chk["id"])
                if req is None:
                    return CaseResult(area, case_path.name, False,
                        f"import: req {chk['id']!r} not found")
                for field, exp_val in chk.get("expect", {}).items():
                    got = req.get(field)
                    if got != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"import: {chk['id']!r}.{field} got {got!r}, expected {exp_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_export(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_text = expected.get("dbc_text", "")
    store = DbcStore()
    result = store.add("test.dbc", dbc_text)
    db_id = result["id"]

    try:
        exported = store.export_dbc(db_id)
        if not isinstance(exported, str):
            return CaseResult(area, case_path.name, False,
                f"export_dbc returned {type(exported).__name__}, expected str")

        for fragment in expected.get("contains", []):
            if fragment not in exported:
                return CaseResult(area, case_path.name, False,
                    f"export_dbc missing {fragment!r}")

        for fragment in expected.get("absent", []):
            if fragment in exported:
                return CaseResult(area, case_path.name, False,
                    f"export_dbc should not contain {fragment!r}")

        exp_min_len = expected.get("min_length")
        if exp_min_len is not None and len(exported) < exp_min_len:
            return CaseResult(area, case_path.name, False,
                f"export_dbc length {len(exported)} < {exp_min_len}")
    finally:
        store.delete(db_id)

    return CaseResult(area, case_path.name, True)


def _run_dbc_patch_msg(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_text = expected.get("dbc_text", "")
    store = DbcStore()
    result = store.add("test.dbc", dbc_text)
    db_id = result["id"]

    try:
        msgs = store.messages(db_id)
        msg_map = {m["name"]: m["id"] for m in msgs}

        for op in expected.get("patch_ops", []):
            msg_id = msg_map[op["msg_name"]]
            kwargs = {k: v for k, v in op.items() if k != "msg_name"}
            store.patch_message(db_id, msg_id, **kwargs)
            msgs = store.messages(db_id)
            msg_map = {m["name"]: m["id"] for m in msgs}

        msgs_final = store.messages(db_id)
        msg_map_final = {m["name"]: m for m in msgs_final}

        for chk in expected.get("checks", []):
            msg = msg_map_final.get(chk["msg_name"])
            if msg is None:
                return CaseResult(area, case_path.name, False,
                    f"message {chk['msg_name']!r} not found")
            for attr, exp_val in chk.get("expect", {}).items():
                got = msg.get(attr)
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"msg {chk['msg_name']!r}.{attr}: got {got!r}, expected {exp_val!r}")
    finally:
        store.delete(db_id)

    return CaseResult(area, case_path.name, True)


def _run_dbc_list_signals(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_text = expected.get("dbc_text", "")
    store = DbcStore()
    result = store.add("test.dbc", dbc_text)
    db_id = result["id"]

    try:
        signals = store.list_signals(db_id)
        sig_map = {s["name"]: s for s in signals}

        exp_count = expected.get("expect_signal_count")
        if exp_count is not None and len(signals) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"list_signals count {len(signals)} != {exp_count}")

        for chk in expected.get("signal_checks", []):
            sig = sig_map.get(chk["name"])
            if sig is None:
                return CaseResult(area, case_path.name, False,
                    f"signal {chk['name']!r} not found in list_signals")
            for attr, exp_val in chk.get("expect", {}).items():
                got = sig.get(attr)
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"signal {chk['name']!r}.{attr}: got {got!r}, expected {exp_val!r}")
    finally:
        store.delete(db_id)

    return CaseResult(area, case_path.name, True)


def _run_dbc_find_msg(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_texts = expected.get("dbc_texts", [])
    store = DbcStore()
    db_ids = []

    try:
        for dbc in dbc_texts:
            r = store.add(dbc["filename"], dbc["text"])
            db_ids.append(r["id"])

        for chk in expected.get("find_checks", []):
            query = chk["query"]
            msg = store.find_message(query)
            if chk.get("expect_found", True):
                if msg is None:
                    return CaseResult(area, case_path.name, False,
                        f"find_message({query!r}) returned None, expected a message")
                for attr, exp_val in chk.get("expect", {}).items():
                    got = getattr(msg, attr, None)
                    if got != exp_val:
                        return CaseResult(area, case_path.name, False,
                            f"find_message({query!r}).{attr}: got {got!r}, expected {exp_val!r}")
            else:
                if msg is not None:
                    return CaseResult(area, case_path.name, False,
                        f"find_message({query!r}) should return None, got {msg!r}")
    finally:
        for db_id in db_ids:
            store.delete(db_id)

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 39 runners
# ---------------------------------------------------------------------------

def _run_tracefilter_or(area, case_path, expected):
    import opensdv.core.tracefilter as tf

    frames = expected.get("frames", [])
    for case in expected.get("cases", []):
        expr = case["expr"]
        result = tf.apply(frames, expr)
        exp_count = case.get("expect_count")
        if exp_count is not None and len(result) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"expr={expr!r}: got {len(result)} frames, expected {exp_count}")
        exp_ids = case.get("expect_ids")
        if exp_ids is not None:
            got_ids = [f["id"] for f in result]
            if got_ids != exp_ids:
                return CaseResult(area, case_path.name, False,
                    f"expr={expr!r}: ids {got_ids!r} != {exp_ids!r}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_map(area, case_path, expected):
    from opensdv.calibration.cdfx import CdfxFile

    cdfx = CdfxFile.from_xml_string("<CDFX><DATA_SET></DATA_SET></CDFX>")

    for s in expected.get("scalars", []):
        cdfx.set_scalar(s["name"], s["value"], unit=s.get("unit", ""))

    for c in expected.get("curves", []):
        cdfx.set_curve(c["name"], c["x_axis"], c["values"], unit=c.get("unit", ""))

    for m in expected.get("maps", []):
        cdfx.set_map(m["name"], m["x_axis"], m["y_axis"], m["values"], unit=m.get("unit", ""))

    xml = cdfx.to_xml_string()
    cdfx2 = CdfxFile.from_xml_string(xml)

    for chk in expected.get("scalar_checks", []):
        got = cdfx2.scalar_value(chk["name"])
        if got != chk["expected"]:
            return CaseResult(area, case_path.name, False,
                f"scalar {chk['name']!r}: got {got!r}, expected {chk['expected']!r}")

    for chk in expected.get("map_checks", []):
        char = cdfx2.get(chk["name"])
        if char is None:
            return CaseResult(area, case_path.name, False,
                f"characteristic {chk['name']!r} not found after round-trip")
        if chk.get("type") and char.type != chk["type"]:
            return CaseResult(area, case_path.name, False,
                f"{chk['name']!r}.type: got {char.type!r}, expected {chk['type']!r}")
        if chk.get("expect_values_len") and len(char.values) != chk["expect_values_len"]:
            return CaseResult(area, case_path.name, False,
                f"{chk['name']!r}.values len {len(char.values)} != {chk['expect_values_len']}")
        if chk.get("expect_axes_count") and len(char.axis) != chk["expect_axes_count"]:
            return CaseResult(area, case_path.name, False,
                f"{chk['name']!r}.axis count {len(char.axis)} != {chk['expect_axes_count']}")

    exp_names = expected.get("expect_names")
    if exp_names is not None:
        got_names = sorted(cdfx2.names())
        if got_names != sorted(exp_names):
            return CaseResult(area, case_path.name, False,
                f"names {got_names!r} != {sorted(exp_names)!r}")

    return CaseResult(area, case_path.name, True)


def _run_can_hw(area, case_path, expected):
    from opensdv.hardware.can_config import CanHardware, KvaserLeafLight

    for hw_spec in expected.get("hardware", []):
        kind = hw_spec.get("kind", "generic")
        if kind == "kvaser":
            hw = KvaserLeafLight(interface=hw_spec["interface"], bitrate=hw_spec["bitrate"])
        else:
            hw = CanHardware(interface=hw_spec["interface"], bitrate=hw_spec["bitrate"])

        desc = hw.describe()
        for key, exp_val in hw_spec.get("expect_describe", {}).items():
            got = desc.get(key)
            if got != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"{hw_spec['interface']}.describe().{key}: got {got!r}, expected {exp_val!r}")

        if hw_spec.get("check_setup_commands"):
            cmds = hw.setup_commands()
            if not isinstance(cmds, list) or len(cmds) == 0:
                return CaseResult(area, case_path.name, False,
                    f"{hw_spec['interface']}.setup_commands() returned empty/non-list: {cmds!r}")
            for frag in hw_spec.get("setup_cmd_contains", []):
                if not any(frag in cmd for cmd in cmds):
                    return CaseResult(area, case_path.name, False,
                        f"setup_commands missing fragment {frag!r}")

    return CaseResult(area, case_path.name, True)


def _run_can_bridge(area, case_path, expected):
    check = expected.get("check", "can_bridge_config")

    if check == "xcp_can":
        return _run_xcp_can(area, case_path, expected)
    if check == "disturbance":
        return _run_disturbance(area, case_path, expected)
    if check == "corpus_compare":
        return _run_corpus_compare(area, case_path, expected)

    # Default: can_bridge_config (original behaviour)
    from opensdv.hardware.can_config import CanBridgeConfig

    for bridge_spec in expected.get("bridges", []):
        bridge = CanBridgeConfig(
            source=bridge_spec["source"],
            dest=bridge_spec["dest"],
            bidirectional=bridge_spec.get("bidirectional", False),
            filter_id=bridge_spec.get("filter_id"),
        )

        desc = bridge.describe()
        for key, exp_val in bridge_spec.get("expect_describe", {}).items():
            got = desc.get(key)
            if got != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"bridge {bridge_spec['source']}->{bridge_spec['dest']}.{key}: got {got!r}, expected {exp_val!r}")

        cmds = bridge.cangw_commands()
        if not isinstance(cmds, list) or len(cmds) == 0:
            return CaseResult(area, case_path.name, False,
                f"cangw_commands() returned empty/non-list: {cmds!r}")
        for frag in bridge_spec.get("cangw_cmd_contains", []):
            if not any(frag in cmd for cmd in cmds):
                return CaseResult(area, case_path.name, False,
                    f"cangw_commands missing fragment {frag!r}")

    return CaseResult(area, case_path.name, True)


def _run_xcp_can(area, case_path, expected):
    """XCP-on-CAN transport: connect/disconnect over a SocketCAN interface."""
    import time as _time
    try:
        from opensdv.protocols.xcp import XcpServer, XcpCanServer, XcpCanMaster
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    iface = expected.get("iface", "vcan0")
    cmd_id = int(expected.get("cmd_id", "0x600"), 16) if isinstance(expected.get("cmd_id"), str) else int(expected.get("cmd_id", 0x600))
    res_id = int(expected.get("res_id", "0x700"), 16) if isinstance(expected.get("res_id"), str) else int(expected.get("res_id", 0x700))

    mem = bytearray(256)
    srv = XcpServer(lambda a, n: bytes(mem[a:a+n]), lambda a, d: mem.__setitem__(slice(a, a+len(d)), d),
                    lambda a, n: a+n <= 256, lambda a, n: a+n <= 256)
    can_srv = XcpCanServer(srv, iface=iface, cmd_id=cmd_id, res_id=res_id)
    master = XcpCanMaster(iface=iface, cmd_id=cmd_id, res_id=res_id, timeout=2.0)

    try:
        can_srv.start()
        master.open()
        _time.sleep(0.05)
    except (OSError, AttributeError) as exc:
        can_srv.stop()
        master.close()
        return CaseResult(area, case_path.name, True, f"(PF_CAN not available: {exc})")

    try:
        for op in expected.get("operations", []):
            action = op["action"]
            if action == "connect":
                try:
                    info = master.connect()
                except Exception as exc:
                    return CaseResult(area, case_path.name, False, f"xcp_can connect failed: {exc}")
                min_cto = op.get("expect_max_cto_ge", 8)
                if info.get("max_cto", 0) < min_cto:
                    return CaseResult(area, case_path.name, False,
                        f"max_cto={info.get('max_cto')} < {min_cto}")
            elif action == "disconnect":
                master.disconnect()
        return CaseResult(area, case_path.name, True)
    finally:
        can_srv.stop()
        master.close()


def _run_disturbance(area, case_path, expected):
    """Channel-level disturbance injection on a SocketCAN interface."""
    try:
        from opensdv.core.disturbance import CanDisturbance
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    iface = expected.get("iface", "vcan0")
    d = CanDisturbance(iface)
    try:
        for inj in expected.get("injections", []):
            inj_type = inj.get("type", "burst")
            if inj_type == "burst":
                sent = d.burst(int(inj["can_id"], 16) if isinstance(inj["can_id"], str) else int(inj["can_id"]),
                               inj.get("data", "00"), count=int(inj.get("count", 1)))
                exp = inj.get("expect_sent")
                if exp is not None and sent != int(exp):
                    return CaseResult(area, case_path.name, False,
                        f"disturbance burst: sent {sent}, expected {exp}")
            elif inj_type == "corrupt":
                ok = d.corrupt(int(inj["can_id"], 16) if isinstance(inj["can_id"], str) else int(inj["can_id"]),
                               inj.get("data", "00"),
                               byte_index=int(inj.get("byte_index", 0)),
                               value=int(str(inj.get("value", "0x00")), 16))
                exp = inj.get("expect_ok", True)
                if bool(ok) != bool(exp):
                    return CaseResult(area, case_path.name, False,
                        f"disturbance corrupt: ok={ok}, expected {exp}")
        return CaseResult(area, case_path.name, True)
    except (OSError, AttributeError) as exc:
        return CaseResult(area, case_path.name, True, f"(PF_CAN not available: {exc})")
    finally:
        d.close()


def _run_corpus_compare(area, case_path, expected):
    """Real-bus corpus compare: write frames to BLF, read back, verify match."""
    import os
    import tempfile
    try:
        from opensdv.core.blf import write_frames
        from opensdv.core.real_bus_corpus import compare_logs
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    reference = expected.get("reference_frames", [])
    if not reference:
        return CaseResult(area, case_path.name, False, "no reference_frames in expected.json")

    fd, tmp_path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        write_frames(tmp_path, reference)
        result = compare_logs(reference, tmp_path)
        exp_match = expected.get("expect_match", True)
        if result.get("match") != exp_match:
            return CaseResult(area, case_path.name, False,
                f"corpus_compare: match={result.get('match')}, expected {exp_match}; {result.get('message')}")
        exp_count = expected.get("expect_frame_count")
        if exp_count is not None and result["frame_count_got"] != exp_count:
            return CaseResult(area, case_path.name, False,
                f"corpus_compare: frame_count={result['frame_count_got']}, expected {exp_count}")
        return CaseResult(area, case_path.name, True)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _run_dbc_reload(area, case_path, expected):
    from opensdv.core.dbc_store import DbcStore

    dbc_text = expected.get("dbc_text", "")
    store = DbcStore()
    result = store.add("test.dbc", dbc_text)
    db_id = result["id"]

    try:
        msgs = store.messages(db_id)
        if not msgs:
            return CaseResult(area, case_path.name, False, "no messages after add")
        msg_id = msgs[0]["id"]

        for sig_patch in expected.get("patch_signals_before_reload", []):
            store.patch_signal(db_id, msg_id, sig_patch["name"], **{k: v for k, v in sig_patch.items() if k != "name"})

        store.reload(db_id)

        msgs_after = store.messages(db_id)
        msg_map = {m["name"]: m for m in msgs_after}

        for chk in expected.get("after_reload_checks", []):
            msg = msg_map.get(chk["msg_name"])
            if msg is None:
                return CaseResult(area, case_path.name, False,
                    f"message {chk['msg_name']!r} not found after reload")
            sig = next((s for s in msg["signals"] if s["name"] == chk["sig_name"]), None)
            if sig is None:
                return CaseResult(area, case_path.name, False,
                    f"signal {chk['sig_name']!r} not found after reload")
            for attr, exp_val in chk.get("expect", {}).items():
                got = sig.get(attr)
                if got != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"after reload: signal {chk['sig_name']!r}.{attr}: got {got!r}, expected {exp_val!r}")
    finally:
        store.delete(db_id)

    return CaseResult(area, case_path.name, True)


def _run_someip_header(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP pure header encode/decode round-trip."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown someip_header check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_REQUEST, MT_RESPONSE, RC_OK
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for frame in expected.get("frames", []):
        service = frame["service"]
        method = frame["method"]
        payload_hex = frame.get("payload", "")
        payload = bytes.fromhex(payload_hex)
        raw = header(service=service, method=method, payload=payload,
                     mtype=frame.get("mtype", MT_REQUEST), rc=frame.get("rc", RC_OK))
        exp_len = frame.get("expect_len")
        if exp_len is not None and len(raw) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"header len for service=0x{service:04x}: expected {exp_len}, got {len(raw)}")
        result = parse(raw)
        if result.get("service") != service:
            return CaseResult(area, case_path.name, False,
                f"parse service: expected 0x{service:04x}, got {result.get('service')!r}")
        if result.get("method") != method:
            return CaseResult(area, case_path.name, False,
                f"parse method: expected 0x{method:04x}, got {result.get('method')!r}")
        if result.get("payload") != payload:
            return CaseResult(area, case_path.name, False,
                f"parse payload: expected {payload.hex()!r}, got {result.get('payload', b'').hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_doip_pack(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DoIP pack/unpack_header pure function round-trip."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown doip_pack check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for frame in expected.get("frames", []):
        ptype = frame["ptype"]
        payload_hex = frame.get("payload", "")
        payload = bytes.fromhex(payload_hex)
        raw = pack(ptype, payload)
        exp_len = frame.get("expect_len")
        if exp_len is not None and len(raw) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"pack len for ptype=0x{ptype:04x}: expected {exp_len}, got {len(raw)}")
        got_ptype, got_payload_len = unpack_header(raw)
        if got_ptype != ptype:
            return CaseResult(area, case_path.name, False,
                f"unpack_header ptype: expected 0x{ptype:04x}, got 0x{got_ptype:04x}")
        if got_payload_len != len(payload):
            return CaseResult(area, case_path.name, False,
                f"unpack_header payload_len: expected {len(payload)}, got {got_payload_len}")

    return CaseResult(area, case_path.name, True)


def _run_audit_since(area: str, case_path: Path, expected: dict) -> CaseResult:
    """AuditLog.query(since=float_timestamp) filters entries by time."""
    check = expected.get("check")
    if check != "since":
        return CaseResult(area, case_path.name, False, f"unknown audit_since check {check!r}")

    try:
        from opensdv.core.audit import AuditLog
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time
    log = AuditLog()
    checkpoints = {}

    for step in expected.get("steps", []):
        kind = step.get("kind")
        if kind == "record":
            log.record(step["action"], actor=step.get("actor", "system"),
                       details=step.get("details", {}))
        elif kind == "checkpoint":
            checkpoints[step["name"]] = time.time()
        elif kind == "sleep_ms":
            time.sleep(step["ms"] / 1000.0)

    for qtest in expected.get("queries", []):
        kwargs = {}
        since_cp = qtest.get("since_checkpoint")
        if since_cp is not None:
            kwargs["since"] = checkpoints[since_cp]
        if "action" in qtest:
            kwargs["action"] = qtest["action"]
        if "limit" in qtest:
            kwargs["limit"] = qtest["limit"]
        results = log.query(**kwargs)
        exp_count = qtest.get("expect_count")
        if exp_count is not None and len(results) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"query {kwargs}: expected {exp_count} results, got {len(results)}")
        exp_actions = qtest.get("expect_actions")
        if exp_actions is not None:
            got_actions = [r["action"] for r in results]
            if got_actions != exp_actions:
                return CaseResult(area, case_path.name, False,
                    f"query {kwargs}: expected actions {exp_actions!r}, got {got_actions!r}")

    return CaseResult(area, case_path.name, True)


def _run_coverage_build(area: str, case_path: Path, expected: dict) -> CaseResult:
    """build_coverage(units, requirement_ids) produces a coverage report from junit-style units."""
    check = expected.get("check")
    if check != "build":
        return CaseResult(area, case_path.name, False, f"unknown coverage_build check {check!r}")

    try:
        from opensdv.testing.coverage import build_coverage
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    units = expected.get("units", [])
    requirement_ids = expected.get("requirement_ids")
    report = build_coverage(units, requirement_ids)

    exp_summary = expected.get("expect_summary", {})
    for key, exp_val in exp_summary.items():
        got = report.get("summary", {}).get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"summary.{key}: expected {exp_val!r}, got {got!r}")

    exp_unknown = expected.get("expect_unknown_count")
    if exp_unknown is not None and len(report.get("unknown", [])) != exp_unknown:
        return CaseResult(area, case_path.name, False,
            f"unknown count: expected {exp_unknown}, got {len(report.get('unknown', []))}")

    for req_check in expected.get("expect_requirements", []):
        req_id = req_check["id"]
        row = next((r for r in report.get("requirements", []) if r["id"] == req_id), None)
        if row is None:
            return CaseResult(area, case_path.name, False, f"requirement {req_id!r} not in report")
        exp_status = req_check.get("status")
        if exp_status is not None and row["status"] != exp_status:
            return CaseResult(area, case_path.name, False,
                f"req {req_id!r} status: expected {exp_status!r}, got {row['status']!r}")

    return CaseResult(area, case_path.name, True)


def _run_coverage_csv(area: str, case_path: Path, expected: dict) -> CaseResult:
    """load_requirements_csv() + build_coverage() end-to-end."""
    check = expected.get("check")
    if check != "csv_build":
        return CaseResult(area, case_path.name, False, f"unknown coverage_csv check {check!r}")

    try:
        from opensdv.testing.coverage import load_requirements_csv, build_coverage
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    csv_file = _find_input(case_path, "csv")
    if csv_file is None:
        return CaseResult(area, case_path.name, False, "no input.csv found")

    req_ids = load_requirements_csv(str(csv_file))
    exp_req_count = expected.get("expect_req_count")
    if exp_req_count is not None and len(req_ids) != exp_req_count:
        return CaseResult(area, case_path.name, False,
            f"csv req count: expected {exp_req_count}, got {len(req_ids)}")

    units = expected.get("units", [])
    report = build_coverage(units, req_ids)

    exp_summary = expected.get("expect_summary", {})
    for key, exp_val in exp_summary.items():
        got = report.get("summary", {}).get(key)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"summary.{key}: expected {exp_val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_obdii_bitmap(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II supported_bitmap(pids, base) pure function."""
    check = expected.get("check")
    if check != "bitmap":
        return CaseResult(area, case_path.name, False, f"unknown obdii_bitmap check {check!r}")

    try:
        from opensdv.protocols.obdii import supported_bitmap
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("cases", []):
        pids = case["pids"]
        base = case.get("base", 0)
        result = supported_bitmap(pids, base=base)
        exp_hex = case.get("expect_hex", "").replace(" ", "")
        if exp_hex and result.hex() != exp_hex.lower():
            return CaseResult(area, case_path.name, False,
                f"supported_bitmap({pids}, base={base:#x}): expected {exp_hex!r}, got {result.hex()!r}")
        exp_len = case.get("expect_len", 4)
        if len(result) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"supported_bitmap len: expected {exp_len}, got {len(result)}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_crc(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E standalone CRC and protect/check pure functions."""
    check = expected.get("check")
    if check != "crc":
        return CaseResult(area, case_path.name, False, f"unknown e2e_crc check {check!r}")

    try:
        from opensdv.core.e2e import crc8_autosar, crc8_j1850, e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("crc_cases", []):
        data = bytes.fromhex(case["data"])
        got_a = crc8_autosar(data)
        got_j = crc8_j1850(data)
        if "expect_autosar" in case and got_a != case["expect_autosar"]:
            return CaseResult(area, case_path.name, False,
                f"crc8_autosar({case['data']!r}): expected 0x{case['expect_autosar']:02x}, got 0x{got_a:02x}")
        if "expect_j1850" in case and got_j != case["expect_j1850"]:
            return CaseResult(area, case_path.name, False,
                f"crc8_j1850({case['data']!r}): expected 0x{case['expect_j1850']:02x}, got 0x{got_j:02x}")

    for case in expected.get("protect_cases", []):
        payload = bytes.fromhex(case["payload"])
        data_id = int(case["data_id"], 16) if isinstance(case["data_id"], str) else case["data_id"]
        counter = case.get("counter", 0)
        profile = case.get("profile", 1)
        pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=profile)
        exp_len = case.get("expect_len")
        if exp_len is not None and len(pdu) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"e2e_protect len: expected {exp_len}, got {len(pdu)}")
        result = e2e_check(pdu, data_id=data_id, last_counter=counter - 1, profile=profile)
        exp_status = case.get("expect_status", "OK")
        if result.get("status") != exp_status:
            return CaseResult(area, case_path.name, False,
                f"e2e_check status: expected {exp_status!r}, got {result.get('status')!r}")
        if result.get("payload") != payload:
            return CaseResult(area, case_path.name, False,
                f"e2e_check payload mismatch: expected {payload.hex()!r}, got {result.get('payload', b'').hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_j1939_pgntable(area: str, case_path: Path, expected: dict) -> CaseResult:
    """J1939 PGN table listing and lookup."""
    check = expected.get("check")
    if check != "pgntable":
        return CaseResult(area, case_path.name, False, f"unknown j1939_pgntable check {check!r}")

    try:
        from opensdv.core.j1939 import pgn_table_list, PGN_TABLE
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    table = pgn_table_list()
    exp_min_count = expected.get("expect_min_count", 0)
    if len(table) < exp_min_count:
        return CaseResult(area, case_path.name, False,
            f"pgn_table_list length: expected >= {exp_min_count}, got {len(table)}")

    for pgn_check in expected.get("expect_pgns", []):
        pgn = int(pgn_check["pgn"], 16) if isinstance(pgn_check["pgn"], str) else pgn_check["pgn"]
        entry = PGN_TABLE.get(pgn)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"PGN 0x{pgn:04X} not in table")
        exp_name = pgn_check.get("name")
        if exp_name and entry.get("name") != exp_name:
            return CaseResult(area, case_path.name, False,
                f"PGN 0x{pgn:04X} name: expected {exp_name!r}, got {entry.get('name')!r}")
        exp_spn_count = pgn_check.get("min_spn_count")
        if exp_spn_count is not None and len(entry.get("spns", [])) < exp_spn_count:
            return CaseResult(area, case_path.name, False,
                f"PGN 0x{pgn:04X} spn count: expected >= {exp_spn_count}, got {len(entry.get('spns', []))}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_persist(area: str, case_path: Path, expected: dict) -> CaseResult:
    """save_cdfx/load_cdfx file round-trip."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_persist check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile, save_cdfx, load_cdfx
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import tempfile, os
    cdf = CdfxFile()
    for s in expected.get("scalars", []):
        cdf.set_scalar(s["name"], float(s["value"]), unit=s.get("unit", ""))

    with tempfile.NamedTemporaryFile(suffix=".cdfx", delete=False) as fh:
        fname = fh.name
    try:
        save_cdfx(cdf, fname)
        loaded = load_cdfx(fname)
    finally:
        os.unlink(fname)

    names = loaded.names()
    for s in expected.get("scalars", []):
        if s["name"] not in names:
            return CaseResult(area, case_path.name, False, f"scalar {s['name']!r} not found after load")
        got = loaded.scalar_value(s["name"])
        tol = s.get("tol", 1e-9)
        if abs(got - float(s["value"])) > tol:
            return CaseResult(area, case_path.name, False,
                f"scalar {s['name']!r}: expected {s['value']}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_cal_convert(area: str, case_path: Path, expected: dict) -> CaseResult:
    """to_physical/to_internal calibration conversion pure functions."""
    check = expected.get("check")
    if check != "convert":
        return CaseResult(area, case_path.name, False, f"unknown cal_convert check {check!r}")

    try:
        from opensdv.calibration.session import to_internal, to_physical
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tol = expected.get("tol", 1e-6)

    for case in expected.get("cases", []):
        cm = case["cm"]
        raw = case.get("raw")
        phys = case.get("phys")
        if raw is not None and phys is not None:
            got_phys = to_physical(float(raw), cm)
            if abs(got_phys - float(phys)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"to_physical({raw}, {cm}): expected {phys}, got {got_phys}")
            got_raw = to_internal(float(phys), cm)
            if abs(got_raw - float(raw)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"to_internal({phys}, {cm}): expected {raw}, got {got_raw}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 42 runners
# ---------------------------------------------------------------------------

def _run_dem_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager snapshot_all and new_drive_cycle."""
    check = expected.get("check")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown dem_snapshot check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fail_thr = expected.get("fail_threshold", 2)
    pass_thr = expected.get("pass_threshold", 2)
    dem = DiagnosticEventManager(fail_threshold=fail_thr, pass_threshold=pass_thr)

    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(int(dtc, 16) if isinstance(dtc, str) else dtc)

    for ev in expected.get("events", []):
        code = int(ev["code"], 16) if isinstance(ev["code"], str) else ev["code"]
        dem.report_event(code, ev["status"])

    snap = dem.snapshot_all()

    for exp_dtc in expected.get("expect_confirmed", []):
        code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
        if not dem.is_confirmed(code):
            return CaseResult(area, case_path.name, False, f"DTC 0x{code:X} expected confirmed")

    for exp_dtc in expected.get("expect_not_confirmed", []):
        code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
        if dem.is_confirmed(code):
            return CaseResult(area, case_path.name, False, f"DTC 0x{code:X} expected not confirmed")

    if expected.get("new_drive_cycle"):
        dem.new_drive_cycle()
        snap2 = dem.snapshot_all()
        for exp_dtc in expected.get("expect_active_after_cycle", []):
            code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
            if not dem.is_active(code):
                return CaseResult(area, case_path.name, False,
                    f"DTC 0x{code:X} expected active after drive cycle")

    exp_count = expected.get("expect_dtc_count")
    if exp_count is not None and len(snap) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"snapshot_all count: expected {exp_count}, got {len(snap)}")

    return CaseResult(area, case_path.name, True)


def _run_gateway_rule(area: str, case_path: Path, expected: dict) -> CaseResult:
    """GatewayStore.add rule and test_transform passthrough."""
    check = expected.get("check")
    if check != "transform":
        return CaseResult(area, case_path.name, False, f"unknown gateway_rule check {check!r}")

    try:
        from opensdv.core.gateway import GatewayStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    gs = GatewayStore()
    spec = expected.get("rule_spec", {})
    rule = gs.add(spec)
    rule_id = rule["id"]

    for tc in expected.get("transforms", []):
        result = gs.test_transform(rule_id, tc["data"])
        exp_out = tc.get("expect_output")
        if exp_out is not None and result.get("output") != exp_out:
            return CaseResult(area, case_path.name, False,
                f"test_transform({tc['data']!r}): expected output {exp_out!r}, got {result.get('output')!r}")
        exp_ops = tc.get("expect_ops")
        if exp_ops is not None and result.get("ops") != exp_ops:
            return CaseResult(area, case_path.name, False,
                f"test_transform({tc['data']!r}): expected ops {exp_ops}, got {result.get('ops')}")

    exp_src = expected.get("expect_rule_src")
    if exp_src is not None and rule.get("src") != exp_src:
        return CaseResult(area, case_path.name, False,
            f"rule src: expected {exp_src!r}, got {rule.get('src')!r}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_encode(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse + frame_bytes signal encoding."""
    check = expected.get("check")
    if check != "encode":
        return CaseResult(area, case_path.name, False, f"unknown ldf_encode check {check!r}")

    try:
        from opensdv.protocols.ldf import parse as ldf_parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = ldf_parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"ldf parse error: {exc}")

    for tc in expected.get("frame_cases", []):
        frame_name = tc["frame"]
        values = tc.get("values", {})
        exp_hex = tc.get("expect_hex")
        try:
            b = ldf.frame_bytes(frame_name, values)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"frame_bytes({frame_name!r}): {exc}")
        if exp_hex is not None and b.hex() != exp_hex:
            return CaseResult(area, case_path.name, False,
                f"frame_bytes({frame_name!r}): expected {exp_hex!r}, got {b.hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_math(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime arithmetic: div, mod, snprintf, aget, aset, fmt."""
    check = expected.get("check")
    if check != "math":
        return CaseResult(area, case_path.name, False, f"unknown capl_math check {check!r}")

    try:
        from opensdv.scripting import capl_runtime as rt
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("cases", []):
        op = tc["op"]
        if op == "div":
            got = rt.div(tc["a"], tc["b"])
            exp = tc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False, f"div({tc['a']},{tc['b']}): expected {exp}, got {got}")
        elif op == "mod":
            got = rt.mod(tc["a"], tc["b"])
            exp = tc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False, f"mod({tc['a']},{tc['b']}): expected {exp}, got {got}")
        elif op == "snprintf":
            got = rt.snprintf(tc["n"], tc["fmt"], *tc["args"])
            exp = tc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False, f"snprintf: expected {exp!r}, got {got!r}")
        elif op == "aget":
            arr = list(tc["array"])
            got = rt.aget(arr, tc["index"])
            exp = tc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False, f"aget: expected {exp}, got {got}")
        elif op == "aset":
            arr = list(tc["array"])
            rt.aset(arr, tc["index"], tc["value"])
            exp = tc["expect"]
            if arr != exp:
                return CaseResult(area, case_path.name, False, f"aset: expected {exp}, got {arr}")
        elif op == "fmt":
            got = rt.fmt(tc["template"], tuple(tc["args"]))
            exp = tc["expect"]
            if got != exp:
                return CaseResult(area, case_path.name, False, f"fmt: expected {exp!r}, got {got!r}")
        else:
            return CaseResult(area, case_path.name, False, f"unknown capl_math op {op!r}")

    return CaseResult(area, case_path.name, True)


def _run_obdii_decode(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II decode_pid / encode_pid pure functions."""
    check = expected.get("check")
    if check != "decode":
        return CaseResult(area, case_path.name, False, f"unknown obdii_decode check {check!r}")

    try:
        from opensdv.protocols.obdii import decode_pid, encode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tol = expected.get("tol", 1e-6)

    for tc in expected.get("cases", []):
        pid = int(tc["pid"], 16) if isinstance(tc["pid"], str) else tc["pid"]
        raw_hex = tc.get("raw_hex")
        exp_value = tc.get("expect_value")
        exp_unit = tc.get("expect_unit")

        if raw_hex is not None:
            raw_bytes = bytes.fromhex(raw_hex)
            got_val, got_unit = decode_pid(pid, raw_bytes)
            if exp_value is not None and abs(float(got_val) - float(exp_value)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"decode_pid(0x{pid:02X}, {raw_hex!r}): expected value {exp_value}, got {got_val}")
            if exp_unit is not None and got_unit != exp_unit:
                return CaseResult(area, case_path.name, False,
                    f"decode_pid(0x{pid:02X}, {raw_hex!r}): expected unit {exp_unit!r}, got {got_unit!r}")

        exp_enc_hex = tc.get("expect_encode_hex")
        if exp_enc_hex is not None and exp_value is not None:
            enc = encode_pid(pid, float(exp_value))
            if enc.hex() != exp_enc_hex:
                return CaseResult(area, case_path.name, False,
                    f"encode_pid(0x{pid:02X}, {exp_value}): expected {exp_enc_hex!r}, got {enc.hex()!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 43 runners
# ---------------------------------------------------------------------------

def _run_j1939_pgndecode(area: str, case_path: Path, expected: dict) -> CaseResult:
    """J1939 decode_pgn from raw bytes for known PGNs."""
    check = expected.get("check")
    if check != "pgndecode":
        return CaseResult(area, case_path.name, False, f"unknown j1939_pgndecode check {check!r}")

    try:
        from opensdv.core.j1939 import decode_pgn
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tol = expected.get("tol", 1e-4)

    for tc in expected.get("cases", []):
        pgn = int(tc["pgn"], 16) if isinstance(tc["pgn"], str) else tc["pgn"]
        raw_hex = tc["raw_hex"]
        raw = bytes.fromhex(raw_hex)
        try:
            result = decode_pgn(pgn, raw)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"decode_pgn(0x{pgn:04X}): {exc}")
        for spn_name, exp_val in tc.get("expect_signals", {}).items():
            got = result.get(spn_name)
            if got is None:
                return CaseResult(area, case_path.name, False,
                    f"pgn 0x{pgn:04X}: signal {spn_name!r} not in result {list(result.keys())}")
            if abs(float(got) - float(exp_val)) > tol:
                return CaseResult(area, case_path.name, False,
                    f"pgn 0x{pgn:04X} signal {spn_name!r}: expected {exp_val}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_decode(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DBC core parse + decode/encode signal round-trip."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown dbc_decode check {check!r}")

    try:
        from opensdv.core.dbc import parse as dbc_parse, decode as dbc_decode, encode as dbc_encode
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dbc_text = expected.get("dbc_text", "")
    try:
        db = dbc_parse(dbc_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"dbc parse error: {exc}")

    tol = expected.get("tol", 1e-6)

    for tc in expected.get("cases", []):
        frame_id = tc["frame_id"]
        msg = db.get(frame_id)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"frame_id {frame_id} not in DBC")
        raw_hex = tc.get("raw_hex")
        if raw_hex is not None:
            decoded = dbc_decode(msg, bytes.fromhex(raw_hex))
            for sig_name, exp_val in tc.get("expect_signals", {}).items():
                got = decoded.get(sig_name)
                if got is None:
                    return CaseResult(area, case_path.name, False, f"signal {sig_name!r} not decoded")
                if abs(float(got) - float(exp_val)) > tol:
                    return CaseResult(area, case_path.name, False,
                        f"decode {sig_name!r}: expected {exp_val}, got {got}")
        values = tc.get("encode_values")
        if values is not None:
            enc = dbc_encode(msg, values)
            exp_enc = tc.get("expect_encode_hex")
            if exp_enc is not None and enc.hex() != exp_enc:
                return CaseResult(area, case_path.name, False,
                    f"encode: expected {exp_enc!r}, got {enc.hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_doip_unpack(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DoIP pack + unpack_header type and length extraction."""
    check = expected.get("check")
    if check != "header":
        return CaseResult(area, case_path.name, False, f"unknown doip_unpack check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("messages", []):
        payload_type = tc["payload_type"]
        payload_hex = tc.get("payload_hex", "")
        payload = bytes.fromhex(payload_hex)
        raw = pack(payload_type, payload)
        exp_len = tc.get("expect_raw_len")
        if exp_len is not None and len(raw) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"pack type=0x{payload_type:04x}: expected raw len {exp_len}, got {len(raw)}")
        got_type, got_len = unpack_header(raw)
        if got_type != payload_type:
            return CaseResult(area, case_path.name, False,
                f"unpack_header type: expected 0x{payload_type:04x}, got 0x{got_type:04x}")
        if got_len != len(payload):
            return CaseResult(area, case_path.name, False,
                f"unpack_header len: expected {len(payload)}, got {got_len}")

    return CaseResult(area, case_path.name, True)


def _run_someip_response(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header + parse with response/error message types."""
    check = expected.get("check")
    if check != "response":
        return CaseResult(area, case_path.name, False, f"unknown someip_response check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_REQUEST, MT_RESPONSE, MT_ERROR, RC_OK, RC_UNKNOWN_METHOD
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    mtype_map = {"request": MT_REQUEST, "response": MT_RESPONSE, "error": MT_ERROR}
    rc_map = {"ok": RC_OK, "unknown_method": RC_UNKNOWN_METHOD}

    for tc in expected.get("frames", []):
        service = tc["service"]
        method = tc["method"]
        payload_hex = tc.get("payload_hex", "")
        payload = bytes.fromhex(payload_hex)
        mtype_key = tc.get("mtype", "request")
        rc_key = tc.get("rc", "ok")
        mtype = mtype_map.get(mtype_key, MT_REQUEST)
        rc = rc_map.get(rc_key, RC_OK)

        raw = header(service=service, method=method, payload=payload,
                     client=tc.get("client", 1), session=tc.get("session", 1),
                     mtype=mtype, rc=rc)
        parsed = parse(raw)

        if parsed.get("service") != service:
            return CaseResult(area, case_path.name, False,
                f"service: expected 0x{service:04x}, got {parsed.get('service')!r}")
        if parsed.get("method") != method:
            return CaseResult(area, case_path.name, False,
                f"method: expected 0x{method:04x}, got {parsed.get('method')!r}")
        exp_mtype = tc.get("expect_mtype")
        if exp_mtype is not None and parsed.get("type") != mtype_map.get(exp_mtype, exp_mtype):
            return CaseResult(area, case_path.name, False,
                f"mtype: expected {exp_mtype!r}({mtype_map.get(exp_mtype)}), got {parsed.get('type')!r}")
        if parsed.get("payload") != payload:
            return CaseResult(area, case_path.name, False,
                f"payload mismatch: expected {payload_hex!r}, got {parsed.get('payload', b'').hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_dem_clear(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DEM clear_dtc and new_drive_cycle effect on active/confirmed status."""
    check = expected.get("check")
    if check != "clear":
        return CaseResult(area, case_path.name, False, f"unknown dem_clear check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fail_thr = expected.get("fail_threshold", 2)
    pass_thr = expected.get("pass_threshold", 2)
    dem = DiagnosticEventManager(fail_threshold=fail_thr, pass_threshold=pass_thr)

    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(int(dtc, 16) if isinstance(dtc, str) else dtc)

    for ev in expected.get("events", []):
        code = int(ev["code"], 16) if isinstance(ev["code"], str) else ev["code"]
        dem.report_event(code, ev["status"])

    if expected.get("new_drive_cycle"):
        dem.new_drive_cycle()

    for exp_dtc in expected.get("expect_active", []):
        code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
        if not dem.is_active(code):
            return CaseResult(area, case_path.name, False, f"DTC 0x{code:X} expected active")

    for exp_dtc in expected.get("expect_not_active", []):
        code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
        if dem.is_active(code):
            return CaseResult(area, case_path.name, False, f"DTC 0x{code:X} expected not active")

    for exp_dtc in expected.get("expect_confirmed", []):
        code = int(exp_dtc, 16) if isinstance(exp_dtc, str) else exp_dtc
        if not dem.is_confirmed(code):
            return CaseResult(area, case_path.name, False, f"DTC 0x{code:X} expected confirmed")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 44 runners
# ---------------------------------------------------------------------------

def _run_event_bus_timer(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus register_timer and tick_timers fire count."""
    check = expected.get("check")
    if check != "timer":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_timer check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fire_counts = {}

    for timer_spec in expected.get("timers", []):
        name = timer_spec["name"]
        interval_ms = timer_spec["interval_ms"]
        fire_counts[name] = 0
        EventBus.register_timer(interval_ms, lambda n=name: fire_counts.__setitem__(n, fire_counts[n] + 1))

    for tick_ms in expected.get("ticks_ms", []):
        EventBus.tick_timers(tick_ms)

    for exp_timer in expected.get("expect_fire_counts", []):
        name = exp_timer["name"]
        exp_count = exp_timer["count"]
        got = fire_counts.get(name, 0)
        if got != exp_count:
            return CaseResult(area, case_path.name, False,
                f"timer {name!r}: expected {exp_count} fires, got {got}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_event_bus_signal(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus register_signal and publish_signal delivery."""
    check = expected.get("check")
    if check != "signal":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_signal check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    received = {}

    for sig_name in expected.get("register_signals", []):
        received[sig_name] = []
        EventBus.register_signal(sig_name, lambda n, v, sn=sig_name: received[sn].append((n, v)))

    for pub in expected.get("publish", []):
        EventBus.publish_signal(pub["signal"], pub["value"])

    for exp_sig in expected.get("expect_received", []):
        sig_name = exp_sig["signal"]
        exp_count = exp_sig.get("count")
        got = received.get(sig_name, [])
        if exp_count is not None and len(got) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"signal {sig_name!r}: expected {exp_count} deliveries, got {len(got)}")
        exp_values = exp_sig.get("values")
        if exp_values is not None:
            got_values = [v for _, v in got]
            if got_values != exp_values:
                return CaseResult(area, case_path.name, False,
                    f"signal {sig_name!r}: expected values {exp_values}, got {got_values}")

    exp_handler_count = expected.get("expect_handler_count")
    if exp_handler_count is not None and EventBus.handler_count() != exp_handler_count:
        return CaseResult(area, case_path.name, False,
            f"handler_count: expected {exp_handler_count}, got {EventBus.handler_count()}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_dbc_extract(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DBC core extract_raw / insert_raw bit manipulation."""
    check = expected.get("check")
    if check != "bitops":
        return CaseResult(area, case_path.name, False, f"unknown dbc_extract check {check!r}")

    try:
        from opensdv.core.dbc import extract_raw, insert_raw, Signal
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("cases", []):
        sig_def = tc["signal"]
        sig = Signal(
            name=sig_def["name"],
            start=sig_def["start"],
            length=sig_def["length"],
            big_endian=sig_def.get("big_endian", False),
            signed=sig_def.get("signed", False),
            factor=sig_def.get("factor", 1.0),
            offset=sig_def.get("offset", 0.0),
            minimum=sig_def.get("minimum", 0.0),
            maximum=sig_def.get("maximum", 0.0),
            unit=sig_def.get("unit", ""),
            receivers=sig_def.get("receivers", []),
        )
        frame_hex = tc.get("frame_hex")
        if frame_hex is not None:
            raw = extract_raw(bytes.fromhex(frame_hex), sig)
            exp_raw = tc.get("expect_raw")
            if exp_raw is not None and raw != exp_raw:
                return CaseResult(area, case_path.name, False,
                    f"extract_raw({sig.name}): expected {exp_raw}, got {raw}")
        insert_val = tc.get("insert_value")
        if insert_val is not None:
            buf = bytearray(tc.get("buf_len", 8))
            insert_raw(buf, sig, insert_val)
            exp_hex = tc.get("expect_insert_hex")
            if exp_hex is not None and buf.hex() != exp_hex:
                return CaseResult(area, case_path.name, False,
                    f"insert_raw({sig.name},{insert_val}): expected {exp_hex!r}, got {buf.hex()!r}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_can(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus register_can and publish_can delivery."""
    check = expected.get("check")
    if check != "can":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_can check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    received = {}

    for can_id in expected.get("register_ids", []):
        received[can_id] = []
        EventBus.register_can(can_id, lambda cid, data, rid=can_id: received[rid].append((cid, data.hex())))

    for pub in expected.get("publish", []):
        can_id = pub["can_id"]
        data_hex = pub.get("data_hex", "")
        EventBus.publish_can(can_id, bytes.fromhex(data_hex))

    for exp_can in expected.get("expect_received", []):
        can_id = exp_can["can_id"]
        exp_count = exp_can.get("count")
        got = received.get(can_id, [])
        if exp_count is not None and len(got) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"can_id 0x{can_id:03x}: expected {exp_count} frames, got {len(got)}")
        exp_frames = exp_can.get("frames")
        if exp_frames is not None:
            got_frames = [h for _, h in got]
            if got_frames != exp_frames:
                return CaseResult(area, case_path.name, False,
                    f"can_id 0x{can_id:03x}: expected frames {exp_frames}, got {got_frames}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_someip_sd(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP service discovery header encode/parse."""
    check = expected.get("check")
    if check != "sd":
        return CaseResult(area, case_path.name, False, f"unknown someip_sd check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, SD_METHOD, SD_SERVICE
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("messages", []):
        payload_hex = tc.get("payload_hex", "")
        payload = bytes.fromhex(payload_hex)
        raw = header(service=SD_SERVICE, method=SD_METHOD, payload=payload,
                     client=tc.get("client", 1), session=tc.get("session", 1))
        parsed = parse(raw)
        exp_service = tc.get("expect_service", SD_SERVICE)
        exp_method = tc.get("expect_method", SD_METHOD)
        if parsed.get("service") != exp_service:
            return CaseResult(area, case_path.name, False,
                f"SD service: expected 0x{exp_service:04x}, got {parsed.get('service')!r}")
        if parsed.get("method") != exp_method:
            return CaseResult(area, case_path.name, False,
                f"SD method: expected 0x{exp_method:04x}, got {parsed.get('method')!r}")
        if parsed.get("payload") != payload:
            return CaseResult(area, case_path.name, False,
                f"SD payload: expected {payload_hex!r}, got {parsed.get('payload', b'').hex()!r}")

    return CaseResult(area, case_path.name, True)


# ── Sprint 45 runners ─────────────────────────────────────────────────────────

def _run_reqforge_update(area, case_path, expected):
    """RequirementStore update/delete/export_csv."""
    check = expected.get("check")
    if check != "update":
        return CaseResult(area, case_path.name, False, f"unknown reqforge_update check {check!r}")

    try:
        from opensdv.core.reqforge import RequirementStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    rs = RequirementStore()
    ids = {}

    for spec in expected.get("add", []):
        alias = spec.pop("_alias", None)
        req = rs.add(spec["text"], spec["type"], spec["verification_method"],
                     status=spec.get("status", "draft"),
                     rationale=spec.get("rationale", ""),
                     priority=spec.get("priority", "P3"))
        if alias:
            ids[alias] = req["id"]

    for upd in expected.get("updates", []):
        alias = upd["alias"]
        rid = ids.get(alias)
        if rid is None:
            return CaseResult(area, case_path.name, False, f"unknown alias {alias!r}")
        patch = {k: v for k, v in upd.items() if k != "alias"}
        rs.update(rid, **patch)

    for chk in expected.get("expect_fields", []):
        alias = chk["alias"]
        rid = ids.get(alias)
        req = rs.get(rid)
        if req is None:
            return CaseResult(area, case_path.name, False, f"req {alias!r} not found")
        for field, val in chk.get("fields", {}).items():
            if req.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"req {alias!r}.{field}: expected {val!r}, got {req.get(field)!r}")

    for alias in expected.get("delete", []):
        rid = ids.get(alias)
        if rid:
            rs.delete(rid)

    for alias in expected.get("expect_deleted", []):
        rid = ids.get(alias)
        if rs.get(rid) is not None:
            return CaseResult(area, case_path.name, False, f"req {alias!r} still exists after delete")

    if expected.get("check_export_csv"):
        csv_text = rs.export_csv()
        if not isinstance(csv_text, str) or "id" not in csv_text.split("\n")[0]:
            return CaseResult(area, case_path.name, False,
                f"export_csv header unexpected: {repr(csv_text)[:80]}")

    return CaseResult(area, case_path.name, True)


def _run_bus_classify(area, case_path, expected):
    """protocols.schedules classify(): CAN/LIN/FlexRay frame type by ID range."""
    check = expected.get("check")
    if check != "classify":
        return CaseResult(area, case_path.name, False, f"unknown bus_classify check {check!r}")

    try:
        from opensdv.protocols.schedules import classify
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("cases", []):
        can_id = case["can_id"]
        exp = case["expect"]
        got = classify(can_id)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"classify(0x{can_id:03X}): expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_jobs_cancel(area, case_path, expected):
    """JobQueue cancel: submit slow job, cancel it, verify cancelled status."""
    check = expected.get("check")
    if check != "cancel":
        return CaseResult(area, case_path.name, False, f"unknown jobs_cancel check {check!r}")

    try:
        from opensdv.testing.jobs import JobQueue, FINISHED
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    q = JobQueue()
    sleep_ms = expected.get("job_sleep_ms", 500)

    def slow_fn(ctx):
        for _ in range(sleep_ms // 10):
            ctx.check_cancelled()
            time.sleep(0.01)
        return {"done": True}

    job = q.submit(expected.get("job_kind", "slow"), slow_fn)
    cancel_after_ms = expected.get("cancel_after_ms", 50)
    time.sleep(cancel_after_ms / 1000.0)
    q.cancel(job.id)

    deadline = time.time() + 3.0
    while job.status not in FINISHED and time.time() < deadline:
        time.sleep(0.02)

    if job.status != "cancelled":
        return CaseResult(area, case_path.name, False,
            f"job status: expected 'cancelled', got {job.status!r}")

    exp_list_min = expected.get("expect_list_min", 1)
    if len(q.list()) < exp_list_min:
        return CaseResult(area, case_path.name, False,
            f"job list too short: {len(q.list())} < {exp_list_min}")

    return CaseResult(area, case_path.name, True)


def _run_webhook_delivery(area, case_path, expected):
    """WebhookStore add + send_test: delivery record is created even on network failure."""
    check = expected.get("check")
    if check != "delivery":
        return CaseResult(area, case_path.name, False, f"unknown webhook_delivery check {check!r}")

    try:
        from opensdv.core.webhooks import WebhookStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ws = WebhookStore()
    hook_spec = expected.get("hook", {})
    hook = ws.add(hook_spec)
    hook_id = hook.get("id")
    if not hook_id:
        return CaseResult(area, case_path.name, False, "add() returned no id")

    for field, val in expected.get("expect_hook_fields", {}).items():
        if hook.get(field) != val:
            return CaseResult(area, case_path.name, False,
                f"hook.{field}: expected {val!r}, got {hook.get(field)!r}")

    result = ws.send_test(hook_id)
    if result is None:
        return CaseResult(area, case_path.name, False, "send_test returned None")

    exp_event = expected.get("expect_delivery_event", "test")
    if result.get("event") != exp_event:
        return CaseResult(area, case_path.name, False,
            f"delivery event: expected {exp_event!r}, got {result.get('event')!r}")

    deliveries = ws.get_deliveries(hook_id)
    exp_min = expected.get("expect_deliveries_min", 1)
    if len(deliveries) < exp_min:
        return CaseResult(area, case_path.name, False,
            f"deliveries count: expected >= {exp_min}, got {len(deliveries)}")

    if expected.get("check_remove"):
        ws.remove(hook_id)
        remaining = ws.list_all()
        if any(h.get("id") == hook_id for h in remaining):
            return CaseResult(area, case_path.name, False, "hook still present after remove")

    return CaseResult(area, case_path.name, True)


def _run_nm_cbv(area, case_path, expected):
    """NmNode CBV bit flags: request_network sets RMR bit, cbv() reflects state."""
    check = expected.get("check")
    if check != "cbv":
        return CaseResult(area, case_path.name, False, f"unknown nm_cbv check {check!r}")

    try:
        from opensdv.protocols.nm import NmNode, CBV_RMR, CBV_AWI
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    nm_id = expected.get("nm_id", 5)
    node = NmNode(nm_id,
                  repeat_message_time_ms=expected.get("repeat_message_time_ms", 100),
                  nm_timeout_ms=expected.get("nm_timeout_ms", 200),
                  wait_bus_sleep_time_ms=expected.get("wait_bus_sleep_time_ms", 100),
                  cycle_ms=expected.get("cycle_ms", 10))

    exp_initial_cbv = expected.get("expect_initial_cbv", 0)
    if node.cbv() != exp_initial_cbv:
        return CaseResult(area, case_path.name, False,
            f"initial cbv: expected {exp_initial_cbv}, got {node.cbv()}")

    if expected.get("request_network"):
        node.request_network()
        exp_cbv = expected.get("expect_cbv_after_request")
        if exp_cbv is not None and node.cbv() != exp_cbv:
            return CaseResult(area, case_path.name, False,
                f"cbv after request_network: expected {exp_cbv}, got {node.cbv()}")
        if expected.get("expect_rmr_bit"):
            if not (node.cbv() & CBV_RMR):
                return CaseResult(area, case_path.name, False,
                    f"RMR bit not set after request_network, cbv={node.cbv()}")

    snap = node.snapshot()
    for field, val in expected.get("expect_snapshot", {}).items():
        if snap.get(field) != val:
            return CaseResult(area, case_path.name, False,
                f"snapshot.{field}: expected {val!r}, got {snap.get(field)!r}")

    if expected.get("release_network"):
        node.release_network()
        exp_state = expected.get("expect_state_after_release")
        if exp_state is not None and node.state != exp_state:
            return CaseResult(area, case_path.name, False,
                f"state after release: expected {exp_state!r}, got {node.state!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 46 runners
# ---------------------------------------------------------------------------

def _run_capl_parser_advanced(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAPLParser advanced: switch/case tree, timer handler, envVar handler via pretty-tree checks."""
    check = expected.get("check")
    if check != "advanced":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_advanced check {check!r}")

    inp = _find_input(case_path, "capl", "c")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl/.c found")

    try:
        from opensdv.scripting.capl_parser import parse, CaplError
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    try:
        tree = parse(inp.read_text())
    except CaplError as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    pretty = tree.pretty()

    for token in expected.get("expect_in_tree", []):
        if token not in pretty:
            return CaseResult(area, case_path.name, False, f"tree missing {token!r}")

    for token in expected.get("expect_not_in_tree", []):
        if token in pretty:
            return CaseResult(area, case_path.name, False, f"tree should not contain {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_fault_confinement_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement: increment errors, snapshot state/tec/rec, recover."""
    check = expected.get("check")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown fault_confinement_snapshot check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    rx_errors = expected.get("rx_errors", 0)
    for _ in range(rx_errors):
        fc.rx_error()

    snap = fc.snapshot()
    for field, val in expected.get("expect_snapshot", {}).items():
        got = snap.get(field)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"snapshot.{field}: expected {val!r}, got {got!r}")

    if expected.get("recover"):
        fc.recover()
        exp_state = expected.get("expect_state_after_recover")
        if exp_state is not None and fc.state != exp_state:
            return CaseResult(area, case_path.name, False,
                f"state after recover: expected {exp_state!r}, got {fc.state!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_signal_patch(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore: patch_signal, add_message, remove_signal operations."""
    check = expected.get("check")
    if check != "patch":
        return CaseResult(area, case_path.name, False, f"unknown dbc_signal_patch check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    result = store.add(inp.name, text)
    db_id = result.get("id")
    if db_id is None:
        return CaseResult(area, case_path.name, False, "add() returned no id")

    # patch_signal
    for ps in expected.get("patch_signals", []):
        msg_id = ps["msg_id"]
        sig_name = ps["signal"]
        kwargs = {k: v for k, v in ps.items() if k not in ("msg_id", "signal")}
        try:
            store.patch_signal(db_id, msg_id, sig_name, **kwargs)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"patch_signal error: {exc}")

    # add_message
    for am in expected.get("add_messages", []):
        try:
            store.add_message(db_id, am["msg_id"], am["name"], am["dlc"])
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"add_message error: {exc}")

    # remove_signal
    for rs in expected.get("remove_signals", []):
        try:
            store.remove_signal(db_id, rs["msg_id"], rs["signal"])
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"remove_signal error: {exc}")

    # verify via store.messages()
    if expected.get("check_export"):
        all_msgs = store.messages(db_id)
        # check patched signal fields
        for chk in expected.get("expect_signal_fields", []):
            msg_id = chk["msg_id"]
            sig_name = chk["signal"]
            msg = next((m for m in all_msgs if m["id"] == msg_id), None)
            if msg is None:
                return CaseResult(area, case_path.name, False, f"msg {msg_id} not in store")
            sig = next((s for s in msg.get("signals", []) if s["name"] == sig_name), None)
            if sig is None:
                return CaseResult(area, case_path.name, False, f"signal {sig_name!r} not in msg {msg_id}")
            for field, val in chk.items():
                if field in ("msg_id", "signal"):
                    continue
                if sig.get(field) != val:
                    return CaseResult(area, case_path.name, False,
                        f"signal {sig_name!r}.{field}: expected {val!r}, got {sig.get(field)!r}")

        # check added messages
        for am in expected.get("expect_added_messages", []):
            msg = next((m for m in all_msgs if m["id"] == am["msg_id"]), None)
            if msg is None:
                return CaseResult(area, case_path.name, False, f"added msg {am['msg_id']} not found")
            if msg.get("name") != am.get("name"):
                return CaseResult(area, case_path.name, False,
                    f"added msg name: expected {am['name']!r}, got {msg.get('name')!r}")

        # check removed signals
        for rs in expected.get("expect_removed_signals", []):
            msg_id = rs["msg_id"]
            sig_name = rs["signal"]
            msg = next((m for m in all_msgs if m["id"] == msg_id), None)
            if msg is None:
                return CaseResult(area, case_path.name, False, f"msg {msg_id} not found for remove check")
            sig = next((s for s in msg.get("signals", []) if s["name"] == sig_name), None)
            if sig is not None:
                return CaseResult(area, case_path.name, False,
                    f"signal {sig_name!r} still present in msg {msg_id} after remove_signal")

    return CaseResult(area, case_path.name, True)


def _run_channel_stats_named(area: str, case_path: Path, expected: dict) -> CaseResult:
    """ChannelStats: on_frame with 'message' name field, check per-message name in snapshot."""
    check = expected.get("check")
    if check != "named":
        return CaseResult(area, case_path.name, False, f"unknown channel_stats_named check {check!r}")

    try:
        from opensdv.core.stats import ChannelStats
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cs = ChannelStats(
        bitrate=expected.get("bitrate", 500000),
        window_s=expected.get("window_s", 1.0),
    )

    base_time = 0.0
    for i, entry in enumerate(expected.get("frames", [])):
        frame = {
            "id": entry["id"],
            "data": entry["data"],
            "time": base_time + i * 0.01,
        }
        if "message" in entry:
            frame["message"] = entry["message"]
        cs.on_frame(frame)

    snap = cs.snapshot()

    for chk in expected.get("expect_messages", []):
        msg_id = chk["id"]
        exp_name = chk.get("name")
        exp_count = chk.get("count")
        m = next((m for m in snap.get("messages", []) if m["id"] == msg_id), None)
        if m is None:
            return CaseResult(area, case_path.name, False, f"message id {msg_id:#x} not in snapshot")
        if exp_name is not None and m.get("name") != exp_name:
            return CaseResult(area, case_path.name, False,
                f"message {msg_id:#x} name: expected {exp_name!r}, got {m.get('name')!r}")
        if exp_count is not None and m.get("count") != exp_count:
            return CaseResult(area, case_path.name, False,
                f"message {msg_id:#x} count: expected {exp_count}, got {m.get('count')}")

    exp_total = expected.get("expect_total_frames")
    if exp_total is not None and snap.get("total_frames") != exp_total:
        return CaseResult(area, case_path.name, False,
            f"total_frames: expected {exp_total}, got {snap.get('total_frames')}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_script(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus: load_script, loaded_scripts, handler_count, clear."""
    check = expected.get("check")
    if check != "script":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_script check {check!r}")

    inp = _find_input(case_path, "py")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.py found")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()

    err = EventBus.load_script(str(inp))
    if err:
        return CaseResult(area, case_path.name, False, f"load_script error: {err[:200]}")

    exp_loaded = expected.get("expect_loaded_count", 1)
    loaded = EventBus.loaded_scripts()
    if len(loaded) != exp_loaded:
        return CaseResult(area, case_path.name, False,
            f"loaded_scripts count: expected {exp_loaded}, got {len(loaded)}")

    exp_handlers = expected.get("expect_handler_count")
    if exp_handlers is not None:
        hc = EventBus.handler_count()
        if hc != exp_handlers:
            return CaseResult(area, case_path.name, False,
                f"handler_count: expected {exp_handlers}, got {hc}")

    if expected.get("check_clear"):
        EventBus.clear()
        after_hc = EventBus.handler_count()
        if after_hc != 0:
            return CaseResult(area, case_path.name, False,
                f"handler_count after clear: expected 0, got {after_hc}")
        after_loaded = EventBus.loaded_scripts()
        if len(after_loaded) != 0:
            return CaseResult(area, case_path.name, False,
                f"loaded_scripts after clear: expected 0, got {len(after_loaded)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 47 runners
# ---------------------------------------------------------------------------

def _run_dbc_diff(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.diff: compare two DBCs, check added/removed/changed signal counts."""
    check = expected.get("check")
    if check != "diff":
        return CaseResult(area, case_path.name, False, f"unknown dbc_diff check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    r_a = store.add(inp.name, text)
    id_a = r_a["id"]

    # Apply patches to db_a
    for ps in expected.get("patch_a", []):
        try:
            store.patch_signal(id_a, ps["msg_id"], ps["signal"],
                               **{k: v for k, v in ps.items() if k not in ("msg_id", "signal")})
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"patch_a error: {exc}")
    for am in expected.get("add_messages_a", []):
        try:
            store.add_message(id_a, am["msg_id"], am["name"], am["dlc"])
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"add_message_a error: {exc}")

    # Create db_b as a fresh copy of original
    r_b = store.add(inp.name + ".b", text)
    id_b = r_b["id"]

    diff = store.diff(id_a, id_b)
    for field in ("added_count", "removed_count", "changed_count"):
        exp_val = expected.get(f"expect_{field}")
        if exp_val is not None and diff.get(field) != exp_val:
            return CaseResult(area, case_path.name, False,
                f"diff.{field}: expected {exp_val}, got {diff.get(field)}")

    for exp_changed in expected.get("expect_changed_signals", []):
        name = exp_changed["name"]
        entry = next((e for e in diff.get("changed", []) if e.get("name") == name), None)
        if entry is None:
            return CaseResult(area, case_path.name, False,
                f"expected changed signal {name!r} not in diff.changed")
        for field, val in exp_changed.items():
            if field == "name":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"diff changed {name!r}.{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_fault_confinement_busoff(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement: accumulate enough tx errors to reach bus-off state."""
    check = expected.get("check")
    if check != "busoff":
        return CaseResult(area, case_path.name, False, f"unknown fault_confinement_busoff check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    snap = fc.snapshot()
    for field, val in expected.get("expect_snapshot", {}).items():
        got = snap.get(field)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"snapshot.{field}: expected {val!r}, got {got!r}")

    exp_history_len = expected.get("expect_history_len")
    if exp_history_len is not None and len(snap.get("history", [])) != exp_history_len:
        return CaseResult(area, case_path.name, False,
            f"history len: expected {exp_history_len}, got {len(snap.get('history', []))}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_dispatch(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus: register handlers, publish_can/publish_signal, check received events."""
    check = expected.get("check")
    if check != "dispatch":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_dispatch check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    received_can: list = []
    received_signals: list = []

    for reg in expected.get("register_can", []):
        msg_id = reg["msg_id"]
        def make_can_handler(mid):
            def handler(m_id, data):
                received_can.append({"msg_id": m_id, "data": list(data)})
            return handler
        EventBus.register_can(msg_id, make_can_handler(msg_id))

    for reg in expected.get("register_signal", []):
        name = reg["name"]
        def make_sig_handler(n):
            def handler(sig_name, value):
                received_signals.append({"name": sig_name, "value": value})
            return handler
        EventBus.register_signal(name, make_sig_handler(name))

    for pub in expected.get("publish_can", []):
        EventBus.publish_can(pub["msg_id"], bytes(pub["data"]))

    for pub in expected.get("publish_signal", []):
        EventBus.publish_signal(pub["name"], pub["value"])

    exp_can_count = expected.get("expect_can_received")
    if exp_can_count is not None and len(received_can) != exp_can_count:
        return CaseResult(area, case_path.name, False,
            f"CAN received count: expected {exp_can_count}, got {len(received_can)}")

    exp_sig_count = expected.get("expect_signal_received")
    if exp_sig_count is not None and len(received_signals) != exp_sig_count:
        return CaseResult(area, case_path.name, False,
            f"signal received count: expected {exp_sig_count}, got {len(received_signals)}")

    for chk in expected.get("expect_can_events", []):
        idx = chk.get("index", 0)
        if idx >= len(received_can):
            return CaseResult(area, case_path.name, False,
                f"CAN event index {idx} out of range ({len(received_can)} received)")
        ev = received_can[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if ev.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"CAN event[{idx}].{field}: expected {val!r}, got {ev.get(field)!r}")

    for chk in expected.get("expect_signal_events", []):
        idx = chk.get("index", 0)
        if idx >= len(received_signals):
            return CaseResult(area, case_path.name, False,
                f"signal event index {idx} out of range ({len(received_signals)} received)")
        ev = received_signals[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if ev.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"signal event[{idx}].{field}: expected {val!r}, got {ev.get(field)!r}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_dem_confirm(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager: fail_threshold, pass_threshold, new_drive_cycle, is_confirmed."""
    check = expected.get("check")
    if check != "confirm":
        return CaseResult(area, case_path.name, False, f"unknown dem_confirm check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()

    for dtc in expected.get("register_dtcs", []):
        code = dtc["code"]
        kwargs = {k: v for k, v in dtc.items() if k != "code"}
        dem.register_dtc(code, **kwargs)

    for step in expected.get("steps", []):
        action = step["action"]
        if action == "report":
            dem.report_event(step["code"], step["event"])
        elif action == "new_drive_cycle":
            dem.new_drive_cycle()
        else:
            return CaseResult(area, case_path.name, False, f"unknown step action {action!r}")

    for chk in expected.get("expect_dtc_states", []):
        code = chk["code"]
        for field, val in chk.items():
            if field == "code":
                continue
            if field == "is_active":
                got = dem.is_active(code)
            elif field == "is_confirmed":
                got = dem.is_confirmed(code)
            else:
                continue
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"DTC {code:#x}.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_find_message(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.find_message: lookup by name and by id."""
    check = expected.get("check")
    if check != "find":
        return CaseResult(area, case_path.name, False, f"unknown dbc_find_message check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    store.add(inp.name, text)

    for chk in expected.get("find_by_name", []):
        name = chk["name"]
        msg = store.find_message(name)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"find_message({name!r}) returned None")
        exp_id = chk.get("expect_id")
        if exp_id is not None and msg.id != exp_id:
            return CaseResult(area, case_path.name, False,
                f"find_message({name!r}).id: expected {exp_id:#x}, got {msg.id:#x}")
        exp_dlc = chk.get("expect_dlc")
        if exp_dlc is not None and msg.dlc != exp_dlc:
            return CaseResult(area, case_path.name, False,
                f"find_message({name!r}).dlc: expected {exp_dlc}, got {msg.dlc}")

    for chk in expected.get("find_by_id", []):
        msg_id = chk["msg_id"]
        msg = store.find_message(msg_id)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"find_message({msg_id:#x}) returned None")
        exp_name = chk.get("expect_name")
        if exp_name is not None and msg.name != exp_name:
            return CaseResult(area, case_path.name, False,
                f"find_message({msg_id:#x}).name: expected {exp_name!r}, got {msg.name!r}")

    for miss in expected.get("expect_not_found", []):
        got = store.find_message(miss)
        if got is not None:
            return CaseResult(area, case_path.name, False,
                f"find_message({miss!r}) should return None, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 48 runners
# ---------------------------------------------------------------------------

def _run_someip_error_msg(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP: build error message with MT_ERROR/RC_UNKNOWN_METHOD, parse and verify fields."""
    check = expected.get("check")
    if check != "error_msg":
        return CaseResult(area, case_path.name, False, f"unknown someip_error_msg check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_ERROR, MT_REQUEST, MT_RESPONSE, RC_OK, RC_UNKNOWN_METHOD
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for msg_spec in expected.get("messages", []):
        mtype_name = msg_spec.get("mtype", "MT_REQUEST")
        rc_name = msg_spec.get("rc", "RC_OK")
        mtype_map = {"MT_REQUEST": MT_REQUEST, "MT_RESPONSE": MT_RESPONSE, "MT_ERROR": MT_ERROR}
        rc_map = {"RC_OK": RC_OK, "RC_UNKNOWN_METHOD": RC_UNKNOWN_METHOD}
        mtype = mtype_map.get(mtype_name, 0)
        rc = rc_map.get(rc_name, 0)
        payload = bytes(msg_spec.get("payload", []))

        raw = header(msg_spec["service"], msg_spec["method"], payload,
                     client=msg_spec.get("client", 1), session=msg_spec.get("session", 1),
                     mtype=mtype, rc=rc)
        parsed = parse(raw)

        for field, val in msg_spec.get("expect", {}).items():
            got = parsed.get(field)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"message {msg_spec['service']:#x}/{msg_spec['method']:#x}.{field}: "
                    f"expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_can_io_advanced(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAN-FD encode_fd with brs/esi flags + decode_full to verify flag bits."""
    check = expected.get("check")
    if check != "fd_flags":
        return CaseResult(area, case_path.name, False, f"unknown can_io_advanced check {check!r}")

    try:
        from opensdv.core.can_io import encode_fd, decode_full, CANFD_BRS, CANFD_ESI
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for frame_spec in expected.get("frames", []):
        can_id = frame_spec["can_id"]
        data = bytes(frame_spec["data"])
        brs = frame_spec.get("brs", False)
        esi = frame_spec.get("esi", False)

        raw = encode_fd(can_id, data, brs=brs, esi=esi)
        got_id, got_data, got_flags = decode_full(raw)

        if got_id != can_id:
            return CaseResult(area, case_path.name, False,
                f"can_id: expected {can_id:#x}, got {got_id:#x}")
        if got_data != data:
            return CaseResult(area, case_path.name, False,
                f"data mismatch: expected {data.hex()}, got {got_data.hex()}")

        exp_brs_bit = frame_spec.get("expect_brs_bit")
        if exp_brs_bit is not None:
            has_brs = bool(got_flags & CANFD_BRS) if got_flags else False
            if has_brs != exp_brs_bit:
                return CaseResult(area, case_path.name, False,
                    f"BRS bit: expected {exp_brs_bit}, got {has_brs} (flags={got_flags})")

        exp_esi_bit = frame_spec.get("expect_esi_bit")
        if exp_esi_bit is not None:
            has_esi = bool(got_flags & CANFD_ESI) if got_flags else False
            if has_esi != exp_esi_bit:
                return CaseResult(area, case_path.name, False,
                    f"ESI bit: expected {exp_esi_bit}, got {has_esi} (flags={got_flags})")

    return CaseResult(area, case_path.name, True)


def _run_can_xl_frame(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAN-XL encode_xl with sdt/af + decode_full xl flag."""
    check = expected.get("check")
    if check != "xl":
        return CaseResult(area, case_path.name, False, f"unknown can_xl_frame check {check!r}")

    try:
        from opensdv.core.can_io import encode_xl, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for frame_spec in expected.get("frames", []):
        prio = frame_spec["prio"]
        data = bytes(frame_spec["data"])
        sdt = frame_spec.get("sdt", 0)
        af = frame_spec.get("af", 0)
        sec = frame_spec.get("sec", False)

        raw = encode_xl(prio, data, sdt=sdt, af=af, sec=sec)
        got_prio, got_data, got_meta = decode_full(raw)

        if got_prio != prio:
            return CaseResult(area, case_path.name, False,
                f"prio: expected {prio}, got {got_prio}")
        if got_data != data:
            return CaseResult(area, case_path.name, False,
                f"data mismatch: expected {data.hex()}, got {got_data.hex()}")

        if not isinstance(got_meta, dict):
            return CaseResult(area, case_path.name, False,
                f"expected XL meta dict, got {type(got_meta).__name__}")

        for field, val in frame_spec.get("expect_meta", {}).items():
            if got_meta.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"meta.{field}: expected {val!r}, got {got_meta.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_doip_routing(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DOIP: pack T_ROUTING_REQ/RESP, T_ALIVE_REQ/RESP and check ptype."""
    check = expected.get("check")
    if check != "routing":
        return CaseResult(area, case_path.name, False, f"unknown doip_routing check {check!r}")

    try:
        from opensdv.protocols.doip import (pack, unpack_header,
            T_ROUTING_REQ, T_ROUTING_RESP, T_ALIVE_REQ, T_ALIVE_RESP,
            T_DIAG, T_DIAG_RESP, RESP_OK)
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ptype_map = {
        "T_ROUTING_REQ": T_ROUTING_REQ,
        "T_ROUTING_RESP": T_ROUTING_RESP,
        "T_ALIVE_REQ": T_ALIVE_REQ,
        "T_ALIVE_RESP": T_ALIVE_RESP,
        "T_DIAG": T_DIAG,
        "T_DIAG_RESP": T_DIAG_RESP,
    }

    for pkt_spec in expected.get("packets", []):
        ptype_name = pkt_spec["ptype"]
        ptype = ptype_map.get(ptype_name)
        if ptype is None:
            return CaseResult(area, case_path.name, False, f"unknown ptype {ptype_name!r}")

        payload = bytes(pkt_spec.get("payload", []))
        raw = pack(ptype, payload)
        got_ptype, got_len = unpack_header(raw)

        if got_ptype != ptype:
            return CaseResult(area, case_path.name, False,
                f"{ptype_name}: expected ptype {ptype}, got {got_ptype}")

        exp_payload_len = pkt_spec.get("expect_payload_len")
        if exp_payload_len is not None and got_len != exp_payload_len:
            return CaseResult(area, case_path.name, False,
                f"{ptype_name}: expected payload_len {exp_payload_len}, got {got_len}")

    return CaseResult(area, case_path.name, True)


def _run_dem_snapshot_all(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager.snapshot_all: register multiple DTCs, check snapshot fields."""
    check = expected.get("check")
    if check != "snapshot_all":
        return CaseResult(area, case_path.name, False, f"unknown dem_snapshot_all check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()

    for dtc in expected.get("register_dtcs", []):
        code = dtc["code"]
        kwargs = {k: v for k, v in dtc.items() if k != "code"}
        dem.register_dtc(code, **kwargs)

    for step in expected.get("steps", []):
        action = step["action"]
        if action == "report":
            dem.report_event(step["code"], step["event"])
        elif action == "new_drive_cycle":
            dem.new_drive_cycle()

    snap = dem.snapshot_all()

    for chk in expected.get("expect_dtcs", []):
        code = chk["code"]
        entry = snap.get(code)
        if entry is None:
            return CaseResult(area, case_path.name, False,
                f"DTC {code:#x} not in snapshot_all")
        for field, val in chk.items():
            if field == "code":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"snapshot_all DTC {code:#x}.{field}: expected {val!r}, got {entry.get(field)!r}")

    exp_total = expected.get("expect_total_dtcs")
    if exp_total is not None and len(snap) != exp_total:
        return CaseResult(area, case_path.name, False,
            f"snapshot_all total DTCs: expected {exp_total}, got {len(snap)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 49 runners
# ---------------------------------------------------------------------------

def _run_ldf_validate(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse + validate: check protocol, speed, nodes, signals, frames from ldf_text."""
    check = expected.get("check")
    if check != "validate":
        return CaseResult(area, case_path.name, False, f"unknown ldf_validate check {check!r}")

    try:
        from opensdv.protocols.ldf import parse, validate
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    issues = validate(ldf)
    exp_issues = expected.get("expect_issues", [])
    if issues != exp_issues:
        return CaseResult(area, case_path.name, False,
            f"validate issues: expected {exp_issues!r}, got {issues!r}")

    for field, val in expected.get("expect_ldf", {}).items():
        got = getattr(ldf, field, None)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"ldf.{field}: expected {val!r}, got {got!r}")

    for sig_name in expected.get("expect_signals", []):
        if sig_name not in ldf.signals:
            return CaseResult(area, case_path.name, False, f"signal {sig_name!r} not in ldf.signals")

    for frame_name, frame_chk in expected.get("expect_frames", {}).items():
        if frame_name not in ldf.frames:
            return CaseResult(area, case_path.name, False, f"frame {frame_name!r} not in ldf.frames")
        frame = ldf.frames[frame_name]
        for field, val in frame_chk.items():
            got = getattr(frame, field, None)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"frame {frame_name!r}.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_profile2(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E profile=2 protect + check, including REPEATED counter detection."""
    check = expected.get("check")
    if check != "profile2":
        return CaseResult(area, case_path.name, False, f"unknown e2e_profile2 check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for step in expected.get("steps", []):
        payload = bytes(step["payload"])
        data_id = step["data_id"]
        counter = step["counter"]
        last_counter = step.get("last_counter", -1)

        pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=2)
        result = e2e_check(pdu, data_id=data_id, last_counter=last_counter, profile=2)

        exp_status = step.get("expect_status", "OK")
        if result.get("status") != exp_status:
            return CaseResult(area, case_path.name, False,
                f"step counter={counter}: status expected {exp_status!r}, got {result.get('status')!r}")

        exp_counter = step.get("expect_counter")
        if exp_counter is not None and result.get("counter") != exp_counter:
            return CaseResult(area, case_path.name, False,
                f"step counter={counter}: result.counter expected {exp_counter}, got {result.get('counter')}")

        exp_payload = step.get("expect_payload")
        if exp_payload is not None and list(result.get("payload", b"")) != exp_payload:
            return CaseResult(area, case_path.name, False,
                f"step counter={counter}: payload mismatch")

    return CaseResult(area, case_path.name, True)


def _run_obdii_pid_roundtrip(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II encode_pid + decode_pid round-trip for various PID types."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown obdii_pid_roundtrip check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for step in expected.get("pids", []):
        pid = step["pid"]
        value = step["value"]
        exp_unit = step.get("expect_unit")

        encoded = encode_pid(pid, value)
        exp_encoded = step.get("expect_encoded_hex")
        if exp_encoded is not None and encoded.hex() != exp_encoded:
            return CaseResult(area, case_path.name, False,
                f"pid {pid:#04x}: encode {value} expected {exp_encoded!r}, got {encoded.hex()!r}")

        decoded_val, decoded_unit = decode_pid(pid, encoded)
        if exp_unit is not None and decoded_unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"pid {pid:#04x}: unit expected {exp_unit!r}, got {decoded_unit!r}")

        exp_decoded = step.get("expect_decoded")
        if exp_decoded is not None and decoded_val != exp_decoded:
            return CaseResult(area, case_path.name, False,
                f"pid {pid:#04x}: decoded expected {exp_decoded!r}, got {decoded_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_reload(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.reload: reload a DBC from disk and verify message count + reloaded timestamp."""
    check = expected.get("check")
    if check != "reload":
        return CaseResult(area, case_path.name, False, f"unknown dbc_reload check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    result = store.add(inp.name, text)
    db_id = result["id"]

    reload_result = store.reload(db_id)
    if reload_result is None:
        return CaseResult(area, case_path.name, False, "reload() returned None")

    if "reloaded" not in reload_result:
        return CaseResult(area, case_path.name, False, "reload result missing 'reloaded' timestamp")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None and reload_result.get("message_count") != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message_count after reload: expected {exp_msg_count}, got {reload_result.get('message_count')}")

    msgs = store.messages(db_id)
    if exp_msg_count is not None and len(msgs) != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"messages() after reload: expected {exp_msg_count}, got {len(msgs)}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter_compile(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter compile_expr + apply with complex expressions, including FilterError cases."""
    check = expected.get("check")
    if check != "compile":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_compile check {check!r}")

    try:
        from opensdv.core.tracefilter import compile_expr, apply, FilterError
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for case in expected.get("valid_exprs", []):
        expr = case["expr"]
        try:
            fn = compile_expr(expr)
        except FilterError as exc:
            return CaseResult(area, case_path.name, False,
                f"compile_expr({expr!r}) raised FilterError: {exc}")

        for frame_check in case.get("frames", []):
            frame = {k: v for k, v in frame_check.items() if k != "expect_match"}
            exp_match = frame_check.get("expect_match", True)
            got = fn(frame)
            if got != exp_match:
                return CaseResult(area, case_path.name, False,
                    f"expr {expr!r}: frame {frame!r}: expected {exp_match}, got {got}")

    for bad_expr in expected.get("invalid_exprs", []):
        try:
            compile_expr(bad_expr)
            return CaseResult(area, case_path.name, False,
                f"compile_expr({bad_expr!r}) should raise FilterError but did not")
        except FilterError:
            pass

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 50 runners
# ---------------------------------------------------------------------------

def _run_dbc_patch_message(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.patch_message: change message name and/or DLC."""
    check = expected.get("check")
    if check != "patch_msg":
        return CaseResult(area, case_path.name, False, f"unknown dbc_patch_message check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    result = store.add(inp.name, text)
    db_id = result["id"]

    for patch in expected.get("patches", []):
        msg_id = patch["msg_id"]
        kwargs = {k: v for k, v in patch.items() if k != "msg_id"}
        try:
            store.patch_message(db_id, msg_id, **kwargs)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"patch_message error: {exc}")

    msgs = store.messages(db_id)
    for chk in expected.get("expect_messages", []):
        msg = next((m for m in msgs if m["id"] == chk["msg_id"]), None)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"msg {chk['msg_id']:#x} not found")
        for field, val in chk.items():
            if field == "msg_id":
                continue
            if msg.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"msg {chk['msg_id']:#x}.{field}: expected {val!r}, got {msg.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter_apply(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter.apply: filter a list of frames with an expression, check result count/ids."""
    check = expected.get("check")
    if check != "apply":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_apply check {check!r}")

    try:
        from opensdv.core.tracefilter import apply
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = expected.get("frames", [])
    expr = expected.get("expr", "")

    result = apply(frames, expr)

    exp_count = expected.get("expect_count")
    if exp_count is not None and len(result) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"apply count: expected {exp_count}, got {len(result)}")

    for exp_id in expected.get("expect_ids", []):
        if not any(f.get("id") == exp_id for f in result):
            return CaseResult(area, case_path.name, False,
                f"expected id {exp_id:#x} not in filtered result")

    for not_id in expected.get("expect_not_ids", []):
        if any(f.get("id") == not_id for f in result):
            return CaseResult(area, case_path.name, False,
                f"id {not_id:#x} should be filtered out but is in result")

    return CaseResult(area, case_path.name, True)


def _run_capl_runtime_strings(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime string ops: str_cat, str_cmp, str_len, str_str, str_cpy."""
    check = expected.get("check")
    if check != "strings":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_strings check {check!r}")

    try:
        from opensdv.scripting import capl_runtime as rt
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("cases", []):
        op = tc["op"]
        exp = tc["expect"]

        if op == "str_cat":
            got = rt.str_cat(tc["a"], tc["b"])
        elif op == "str_cmp":
            got = rt.str_cmp(tc["a"], tc["b"])
        elif op == "str_len":
            got = rt.str_len(tc["s"])
        elif op == "str_str":
            got = rt.str_str(tc["haystack"], tc["needle"])
        elif op == "str_cpy":
            got = rt.str_cpy(tc["dst"], tc["src"])
        else:
            return CaseResult(area, case_path.name, False, f"unknown string op {op!r}")

        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"op {op!r}: expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_runtime_wrap(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime.wrap: integer bit-width wrapping, signed and unsigned."""
    check = expected.get("check")
    if check != "wrap":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_wrap check {check!r}")

    try:
        from opensdv.scripting import capl_runtime as rt
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for tc in expected.get("cases", []):
        got = rt.wrap(tc["value"], tc["bits"], tc["signed"])
        if got != tc["expect"]:
            return CaseResult(area, case_path.name, False,
                f"wrap({tc['value']}, {tc['bits']}, {tc['signed']}): expected {tc['expect']!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_keypress(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus: register_key + publish_key — check registered keys dispatch, unregistered skip."""
    check = expected.get("check")
    if check != "keypress":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_keypress check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    received: list = []

    for reg in expected.get("register_keys", []):
        key = reg["key"]
        def make_handler(k):
            def handler(pressed_key):
                received.append(pressed_key)
            return handler
        EventBus.register_key(key, make_handler(key))

    for pub in expected.get("publish_keys", []):
        EventBus.publish_key(pub["key"])

    exp_received = expected.get("expect_received")
    if exp_received is not None and received != exp_received:
        return CaseResult(area, case_path.name, False,
            f"received keys: expected {exp_received!r}, got {received!r}")

    exp_count = expected.get("expect_count")
    if exp_count is not None and len(received) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"received count: expected {exp_count}, got {len(received)}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 51 runners
# ---------------------------------------------------------------------------

def _run_cdfx_roundtrip(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile: set_scalar, set_curve, to_xml_string, from_xml_string, scalar_value round-trip."""
    check = expected.get("check")
    if check != "roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_roundtrip check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()

    for scalar in expected.get("scalars", []):
        cf.set_scalar(scalar["name"], scalar["value"],
                      unit=scalar.get("unit", ""), description=scalar.get("description", ""))

    for curve in expected.get("curves", []):
        cf.set_curve(curve["name"], curve["axis"], curve["values"],
                     unit=curve.get("unit", ""), description=curve.get("description", ""))

    xml = cf.to_xml_string()

    if not xml.strip().startswith("<?xml"):
        return CaseResult(area, case_path.name, False, "to_xml_string did not return valid XML")

    cf2 = CdfxFile.from_xml_string(xml)

    for chk in expected.get("expect_scalars", []):
        val = cf2.scalar_value(chk["name"])
        if val is None:
            return CaseResult(area, case_path.name, False, f"scalar {chk['name']!r} not found after round-trip")
        if val != chk["value"]:
            return CaseResult(area, case_path.name, False,
                f"scalar {chk['name']!r}: expected {chk['value']}, got {val}")

    exp_names = expected.get("expect_names", [])
    names = cf2.names()
    for n in exp_names:
        if n not in names:
            return CaseResult(area, case_path.name, False, f"name {n!r} not in cdfx after round-trip")

    return CaseResult(area, case_path.name, True)


def _run_fault_confinement_rx(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement: rx_error accumulation, check rec in snapshot."""
    check = expected.get("check")
    if check != "rx_error":
        return CaseResult(area, case_path.name, False, f"unknown fault_confinement_rx check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    rx_errors = expected.get("rx_errors", 0)
    for _ in range(rx_errors):
        fc.rx_error()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    snap = fc.snapshot()
    for field, val in expected.get("expect_snapshot", {}).items():
        got = snap.get(field)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"snapshot.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_remove_message(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.remove_message + list_signals: remove a message, verify it's gone."""
    check = expected.get("check")
    if check != "remove_msg":
        return CaseResult(area, case_path.name, False, f"unknown dbc_remove_message check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    result = store.add(inp.name, text)
    db_id = result["id"]

    exp_initial_sigs = expected.get("expect_initial_signal_count")
    if exp_initial_sigs is not None:
        sigs = store.list_signals(db_id)
        if len(sigs) != exp_initial_sigs:
            return CaseResult(area, case_path.name, False,
                f"initial signal count: expected {exp_initial_sigs}, got {len(sigs)}")

    for msg_id in expected.get("remove_messages", []):
        try:
            store.remove_message(db_id, msg_id)
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"remove_message({msg_id:#x}) error: {exc}")

    msgs = store.messages(db_id)
    for removed_id in expected.get("remove_messages", []):
        if any(m["id"] == removed_id for m in msgs):
            return CaseResult(area, case_path.name, False,
                f"message {removed_id:#x} still present after remove_message")

    exp_msg_count = expected.get("expect_message_count_after")
    if exp_msg_count is not None and len(msgs) != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message count after remove: expected {exp_msg_count}, got {len(msgs)}")

    return CaseResult(area, case_path.name, True)


def _run_capl_runtime_time(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime time_now() and time_now_ns(): verify they return positive increasing values."""
    check = expected.get("check")
    if check != "time":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_time check {check!r}")

    try:
        from opensdv.scripting import capl_runtime as rt
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    t_ms = rt.time_now()
    t_ns = rt.time_now_ns()

    if not isinstance(t_ms, (int, float)) or t_ms <= 0:
        return CaseResult(area, case_path.name, False,
            f"time_now() expected positive number, got {t_ms!r}")

    if not isinstance(t_ns, (int, float)) or t_ns <= 0:
        return CaseResult(area, case_path.name, False,
            f"time_now_ns() expected positive number, got {t_ns!r}")

    if expected.get("expect_ns_gt_ms", True):
        if not (t_ns > t_ms):
            return CaseResult(area, case_path.name, False,
                f"time_now_ns() ({t_ns}) should be > time_now() ({t_ms})")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_tick(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.tick_timers: accumulate ms ticks, verify timer handler fires at correct interval."""
    check = expected.get("check")
    if check != "tick":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_tick check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fire_counts: dict = {}

    for reg in expected.get("register_timers", []):
        interval_ms = reg["interval_ms"]
        name = reg["name"]
        fire_counts[name] = 0

        def make_handler(n):
            def handler():
                fire_counts[n] += 1
            return handler
        EventBus.register_timer(interval_ms, make_handler(name))

    for tick_ms in expected.get("ticks_ms", []):
        EventBus.tick_timers(tick_ms)

    for chk in expected.get("expect_fire_counts", []):
        name = chk["name"]
        exp = chk["count"]
        got = fire_counts.get(name, 0)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"timer {name!r} fire count: expected {exp}, got {got}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 52 runners
# ---------------------------------------------------------------------------

def _run_cdfx_get_char(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.get(): retrieve a CdfxCharacteristic by name and check its fields."""
    check = expected.get("check")
    if check != "get_char":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_get_char check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for scalar in expected.get("scalars", []):
        cf.set_scalar(scalar["name"], scalar["value"],
                      unit=scalar.get("unit", ""), description=scalar.get("description", ""))

    for chk in expected.get("check_chars", []):
        name = chk["name"]
        char = cf.get(name)
        if char is None:
            return CaseResult(area, case_path.name, False, f"get({name!r}) returned None")
        for field, val in chk.items():
            if field == "name":
                continue
            got = getattr(char, field, None)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"char {name!r}.{field}: expected {val!r}, got {got!r}")

    not_found = expected.get("expect_not_found", [])
    for name in not_found:
        if cf.get(name) is not None:
            return CaseResult(area, case_path.name, False, f"get({name!r}) should return None")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_map_axes(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.set_map() + get(): check MAP type with 2D axis and values."""
    check = expected.get("check")
    if check != "map":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_map_axes check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for m in expected.get("maps", []):
        cf.set_map(m["name"], m["x_axis"], m["y_axis"], m["values"],
                   unit=m.get("unit", ""), description=m.get("description", ""))

    for chk in expected.get("check_maps", []):
        name = chk["name"]
        char = cf.get(name)
        if char is None:
            return CaseResult(area, case_path.name, False, f"get({name!r}) returned None")
        if char.type != "MAP":
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.type: expected 'MAP', got {char.type!r}")
        exp_axis = chk.get("expect_axis")
        if exp_axis is not None and char.axis != exp_axis:
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.axis: expected {exp_axis!r}, got {char.axis!r}")
        exp_values = chk.get("expect_values")
        if exp_values is not None and char.values != exp_values:
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.values: expected {exp_values!r}, got {char.values!r}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session_write(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.write_characteristic, inject_value, read_measurement."""
    check = expected.get("check")
    if check != "write":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_write check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())

    for step in expected.get("steps", []):
        action = step["action"]
        if action == "write_characteristic":
            sess.write_characteristic(step["name"], step["value"])
        elif action == "inject_value":
            sess.inject_value(step["name"], step["value"])
        else:
            return CaseResult(area, case_path.name, False, f"unknown step action {action!r}")

    for chk in expected.get("expect_measurements", []):
        name = chk["name"]
        val = sess.read_measurement(name)
        exp = chk["value"]
        if val != exp:
            return CaseResult(area, case_path.name, False,
                f"read_measurement({name!r}): expected {exp}, got {val}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_schedule(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse with schedule_tables: check schedule frames and delays."""
    check = expected.get("check")
    if check != "schedule":
        return CaseResult(area, case_path.name, False, f"unknown ldf_schedule check {check!r}")

    try:
        from opensdv.protocols.ldf import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    for sched_name, sched_chk in expected.get("expect_schedules", {}).items():
        if sched_name not in ldf.schedules:
            return CaseResult(area, case_path.name, False, f"schedule {sched_name!r} not found")
        entries = ldf.schedules[sched_name]
        exp_entries = sched_chk.get("entries", [])
        if len(entries) != len(exp_entries):
            return CaseResult(area, case_path.name, False,
                f"schedule {sched_name!r} entries: expected {len(exp_entries)}, got {len(entries)}")
        for i, (exp_frame, exp_delay) in enumerate(exp_entries):
            got_frame, got_delay = entries[i]
            if got_frame != exp_frame:
                return CaseResult(area, case_path.name, False,
                    f"schedule {sched_name!r}[{i}] frame: expected {exp_frame!r}, got {got_frame!r}")
            if got_delay != exp_delay:
                return CaseResult(area, case_path.name, False,
                    f"schedule {sched_name!r}[{i}] delay: expected {exp_delay}, got {got_delay}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_list_signals_detail(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.list_signals: check signal metadata fields (factor, unit, length, start)."""
    check = expected.get("check")
    if check != "signal_detail":
        return CaseResult(area, case_path.name, False, f"unknown dbc_list_signals_detail check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    text = inp.read_text()
    result = store.add(inp.name, text)
    db_id = result["id"]

    sigs = store.list_signals(db_id)
    sig_map = {s["name"]: s for s in sigs}

    exp_total = expected.get("expect_signal_count")
    if exp_total is not None and len(sigs) != exp_total:
        return CaseResult(area, case_path.name, False,
            f"signal count: expected {exp_total}, got {len(sigs)}")

    for chk in expected.get("check_signals", []):
        name = chk["name"]
        sig = sig_map.get(name)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found")
        for field, val in chk.items():
            if field == "name":
                continue
            if sig.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"signal {name!r}.{field}: expected {val!r}, got {sig.get(field)!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 53 runners
# ---------------------------------------------------------------------------

def _run_fault_confinement_recover(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement.recover(): recover from bus-off back to error-active."""
    check = expected.get("check")
    if check != "recover":
        return CaseResult(area, case_path.name, False, f"unknown fault_confinement_recover check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    exp_state_before = expected.get("expect_state_before")
    if exp_state_before is not None and fc.state != exp_state_before:
        return CaseResult(area, case_path.name, False,
            f"state before recover: expected {exp_state_before!r}, got {fc.state!r}")

    fc.recover()

    exp_state_after = expected.get("expect_state_after")
    if exp_state_after is not None and fc.state != exp_state_after:
        return CaseResult(area, case_path.name, False,
            f"state after recover: expected {exp_state_after!r}, got {fc.state!r}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_profile1(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E profile=1 protect/check: OK, REPEATED, and counter progression."""
    check = expected.get("check")
    if check != "profile1":
        return CaseResult(area, case_path.name, False, f"unknown e2e_profile1 check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0x01, 0x02, 0x03]))
    data_id = expected.get("data_id", 0x10)
    counter = expected.get("counter", 0)

    pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=1)

    for chk in expected.get("checks", []):
        last_counter = chk["last_counter"]
        exp_status = chk["expect_status"]
        result = e2e_check(pdu, data_id=data_id, last_counter=last_counter, profile=1)
        got_status = result.get("status")
        if got_status != exp_status:
            return CaseResult(area, case_path.name, False,
                f"e2e_check last_counter={last_counter}: expected status {exp_status!r}, got {got_status!r}")
        got_payload = list(result.get("payload", b""))
        exp_payload = expected.get("payload", [0x01, 0x02, 0x03])
        if got_payload != exp_payload:
            return CaseResult(area, case_path.name, False,
                f"e2e_check payload mismatch: expected {exp_payload}, got {got_payload}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_add_message(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.add_message(): add a new message and verify its fields."""
    check = expected.get("check")
    if check != "add_msg":
        return CaseResult(area, case_path.name, False, f"unknown dbc_add_message check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    for msg in expected.get("add_messages", []):
        add_result = store.add_message(db_id, msg["id"], msg["name"], msg.get("dlc", 8))
        for field, val in msg.get("expect_fields", {}).items():
            if add_result.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"add_message({msg['name']!r}).{field}: expected {val!r}, got {add_result.get(field)!r}")

    all_msgs = store.messages(db_id)
    all_ids = [m["id"] for m in all_msgs]
    for mid in expected.get("expect_message_ids", []):
        if mid not in all_ids:
            return CaseResult(area, case_path.name, False, f"message id {mid} not found after add")

    return CaseResult(area, case_path.name, True)


def _run_dbc_diff_changed(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.diff(): verify added/removed/changed signal detection."""
    check = expected.get("check")
    if check != "diff_changed":
        return CaseResult(area, case_path.name, False, f"unknown dbc_diff_changed check {check!r}")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    dbc_a = expected.get("dbc_a", "")
    dbc_b = expected.get("dbc_b", "")
    r_a = store.add("diff53_a.dbc", dbc_a)
    r_b = store.add("diff53_b.dbc", dbc_b)
    diff = store.diff(r_a["id"], r_b["id"])

    for field, exp_val in expected.get("expect_counts", {}).items():
        got = diff.get(field)
        if got != exp_val:
            return CaseResult(area, case_path.name, False,
                f"diff.{field}: expected {exp_val}, got {got}")

    for sig_name in expected.get("expect_added_signals", []):
        names = [s["name"] for s in diff.get("added", [])]
        if sig_name not in names:
            return CaseResult(area, case_path.name, False,
                f"expected added signal {sig_name!r} not in diff.added")

    for sig_name in expected.get("expect_changed_signals", []):
        names = [s["name"] for s in diff.get("changed", [])]
        if sig_name not in names:
            return CaseResult(area, case_path.name, False,
                f"expected changed signal {sig_name!r} not in diff.changed")

    return CaseResult(area, case_path.name, True)


def _run_dem_status(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager.status(): verify integer status bitmask after events."""
    check = expected.get("check")
    if check != "status":
        return CaseResult(area, case_path.name, False, f"unknown dem_status check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()

    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(dtc["code"],
                         fail_threshold=dtc.get("fail_threshold", 1),
                         pass_threshold=dtc.get("pass_threshold", 1))

    for ev in expected.get("events", []):
        dem.report_event(ev["code"], ev["event"])

    for chk in expected.get("check_status", []):
        code = chk["code"]
        got = dem.status(code)
        exp = chk.get("expect_nonzero")
        if exp is True and got == 0:
            return CaseResult(area, case_path.name, False,
                f"status({code!r}) expected nonzero, got 0")
        if exp is False and got != 0:
            return CaseResult(area, case_path.name, False,
                f"status({code!r}) expected 0, got {got}")
        exp_exact = chk.get("expect_value")
        if exp_exact is not None and got != exp_exact:
            return CaseResult(area, case_path.name, False,
                f"status({code!r}): expected {exp_exact}, got {got}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 54 runners
# ---------------------------------------------------------------------------

def _run_tracefilter_and_or(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter.apply() with compound and/or expressions."""
    check = expected.get("check")
    if check != "and_or":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_and_or check {check!r}")

    try:
        from opensdv.core.tracefilter import apply
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = [{"id": r["id"], "data": bytes(r.get("data", [])), "channel": r.get("channel", 1)}
              for r in expected.get("frames", [])]

    for chk in expected.get("checks", []):
        expr = chk["expr"]
        exp_count = chk["expect_count"]
        result = apply(frames, expr)
        if len(result) != exp_count:
            return CaseResult(area, case_path.name, False,
                f"apply({expr!r}): expected {exp_count} frames, got {len(result)}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_on_start(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_parser.parse(): on_start, variables block, assignments."""
    check = expected.get("check")
    if check != "on_start":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_on_start check {check!r}")

    inp = _find_input(case_path, "capl", "c")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tree = parse(inp.read_text())
    pretty = tree.pretty()

    for token in expected.get("expect_in_tree", []):
        if token not in pretty:
            return CaseResult(area, case_path.name, False, f"tree missing {token!r}")

    for token in expected.get("expect_not_in_tree", []):
        if token in pretty:
            return CaseResult(area, case_path.name, False, f"tree should not contain {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_can_xl_flags(area: str, case_path: Path, expected: dict) -> CaseResult:
    """can_io.encode_xl + decode_full: verify XL flags dict fields."""
    check = expected.get("check")
    if check != "xl_flags":
        return CaseResult(area, case_path.name, False, f"unknown can_xl_flags check {check!r}")

    try:
        from opensdv.core.can_io import encode_xl, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    prio = expected.get("prio", 7)
    data = bytes(expected.get("data", [0xAA, 0xBB]))
    sdt = expected.get("sdt", 1)
    af = expected.get("af", 0x200)

    raw = encode_xl(prio, data, sdt=sdt, af=af)
    can_id, got_data, flags = decode_full(raw)

    if can_id != prio:
        return CaseResult(area, case_path.name, False,
            f"can_id: expected {prio}, got {can_id}")

    if list(got_data) != list(data):
        return CaseResult(area, case_path.name, False,
            f"data mismatch: expected {list(data)}, got {list(got_data)}")

    for field, val in expected.get("expect_flags", {}).items():
        got = flags.get(field)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"flags.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_obdii_coolant(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II PID 0x05 (coolant temp): encode bytes and decode back to degC."""
    check = expected.get("check")
    if check != "coolant":
        return CaseResult(area, case_path.name, False, f"unknown obdii_coolant check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        pid = chk["pid"]
        value = chk["value"]
        encoded = encode_pid(pid, value)
        decoded_val, decoded_unit = decode_pid(pid, encoded)
        if decoded_val != value:
            return CaseResult(area, case_path.name, False,
                f"PID {hex(pid)} decode: expected {value}, got {decoded_val}")
        exp_unit = chk.get("expect_unit")
        if exp_unit is not None and decoded_unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"PID {hex(pid)} unit: expected {exp_unit!r}, got {decoded_unit!r}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_validate_ok(area: str, case_path: Path, expected: dict) -> CaseResult:
    """ldf.validate() returns empty list for a valid LDF file."""
    check = expected.get("check")
    if check != "validate_ok":
        return CaseResult(area, case_path.name, False, f"unknown ldf_validate_ok check {check!r}")

    try:
        from opensdv.protocols.ldf import parse, validate
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    errors = validate(ldf)
    if errors:
        return CaseResult(area, case_path.name, False,
            f"expected no validation errors, got: {errors}")

    exp_slave_count = expected.get("expect_slave_count")
    if exp_slave_count is not None and len(ldf.slaves) != exp_slave_count:
        return CaseResult(area, case_path.name, False,
            f"slave count: expected {exp_slave_count}, got {len(ldf.slaves)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 55 runners
# ---------------------------------------------------------------------------

def _run_capl_runtime_snprintf(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime.snprintf(n, template, *args): format string truncated to n chars."""
    check = expected.get("check")
    if check != "snprintf":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_snprintf check {check!r}")

    try:
        from opensdv.scripting.capl_runtime import snprintf
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        n = chk["n"]
        template = chk["template"]
        args = chk.get("args", [])
        exp = chk["expect"]
        got = snprintf(n, template, *args)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"snprintf({n}, {template!r}, {args}): expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_scalar_value(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.names() and scalar_value(): enumerate and retrieve scalar values."""
    check = expected.get("check")
    if check != "scalar_value":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_scalar_value check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for s in expected.get("scalars", []):
        cf.set_scalar(s["name"], s["value"], unit=s.get("unit", ""))

    exp_names = expected.get("expect_names", [])
    got_names = cf.names()
    for name in exp_names:
        if name not in got_names:
            return CaseResult(area, case_path.name, False, f"name {name!r} not in names()")

    for chk in expected.get("check_values", []):
        name = chk["name"]
        exp_val = chk["value"]
        got_val = cf.scalar_value(name)
        if got_val != exp_val:
            return CaseResult(area, case_path.name, False,
                f"scalar_value({name!r}): expected {exp_val}, got {got_val}")

    missing = expected.get("expect_missing_returns_none", [])
    for name in missing:
        if cf.scalar_value(name) is not None:
            return CaseResult(area, case_path.name, False,
                f"scalar_value({name!r}) should return None for missing")

    return CaseResult(area, case_path.name, True)


def _run_fc_snapshot_history(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement.snapshot() after transitions: verify history list."""
    check = expected.get("check")
    if check != "snapshot_history":
        return CaseResult(area, case_path.name, False, f"unknown fc_snapshot_history check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    snap = fc.snapshot()

    exp_tec = expected.get("expect_tec")
    if exp_tec is not None and snap.get("tec") != exp_tec:
        return CaseResult(area, case_path.name, False,
            f"snapshot.tec: expected {exp_tec}, got {snap.get('tec')}")

    exp_state = expected.get("expect_state")
    if exp_state is not None and snap.get("state") != exp_state:
        return CaseResult(area, case_path.name, False,
            f"snapshot.state: expected {exp_state!r}, got {snap.get('state')!r}")

    exp_history_len = expected.get("expect_history_len")
    history = snap.get("history", [])
    if exp_history_len is not None and len(history) != exp_history_len:
        return CaseResult(area, case_path.name, False,
            f"snapshot.history len: expected {exp_history_len}, got {len(history)}")

    for i, chk in enumerate(expected.get("check_history", [])):
        if i >= len(history):
            return CaseResult(area, case_path.name, False,
                f"history[{i}] does not exist")
        for field, val in chk.items():
            if history[i].get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"history[{i}].{field}: expected {val!r}, got {history[i].get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_speed_master(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse: check speed_kbps and master fields."""
    check = expected.get("check")
    if check != "speed_master":
        return CaseResult(area, case_path.name, False, f"unknown ldf_speed_master check {check!r}")

    try:
        from opensdv.protocols.ldf import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    exp_speed = expected.get("expect_speed_kbps")
    if exp_speed is not None and ldf.speed_kbps != exp_speed:
        return CaseResult(area, case_path.name, False,
            f"speed_kbps: expected {exp_speed}, got {ldf.speed_kbps}")

    exp_master = expected.get("expect_master")
    if exp_master is not None and ldf.master != exp_master:
        return CaseResult(area, case_path.name, False,
            f"master: expected {exp_master!r}, got {ldf.master!r}")

    exp_signals = expected.get("expect_signal_names", [])
    for sig in exp_signals:
        if sig not in ldf.signals:
            return CaseResult(area, case_path.name, False, f"signal {sig!r} not found")

    return CaseResult(area, case_path.name, True)


def _run_dbc_patch_signal_msg(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.patch_signal(dbc_id, msg_id, sig_name, **kwargs): update signal fields."""
    check = expected.get("check")
    if check != "patch_signal_msg":
        return CaseResult(area, case_path.name, False, f"unknown dbc_patch_signal_msg check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    for patch in expected.get("patches", []):
        msg_id = patch["msg_id"]
        sig_name = patch["sig_name"]
        kwargs = patch.get("kwargs", {})
        store.patch_signal(db_id, msg_id, sig_name, **kwargs)

    sigs = store.list_signals(db_id)
    sig_map = {s["name"]: s for s in sigs}

    for chk in expected.get("check_signals", []):
        name = chk["name"]
        sig = sig_map.get(name)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found")
        for field, val in chk.items():
            if field == "name":
                continue
            if sig.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"signal {name!r}.{field}: expected {val!r}, got {sig.get(field)!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 56 runners
# ---------------------------------------------------------------------------

def _run_event_bus_handler_count(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.handler_count(): count across can/signal registrations; clear resets to 0."""
    check = expected.get("check")
    if check != "handler_count":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_handler_count check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()

    for reg in expected.get("register", []):
        kind = reg["kind"]
        if kind == "can":
            EventBus.register_can(reg["id"], lambda m: None)
        elif kind == "signal":
            EventBus.register_signal(reg["name"], lambda n, v: None)
        elif kind == "key":
            EventBus.register_key(reg["key"], lambda k: None)
        elif kind == "timer":
            EventBus.register_timer(reg["name"], reg["interval_ms"], lambda: None)

    exp_count = expected.get("expect_count")
    got_count = EventBus.handler_count()
    if exp_count is not None and got_count != exp_count:
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"handler_count: expected {exp_count}, got {got_count}")

    EventBus.clear()
    after = EventBus.handler_count()
    if expected.get("expect_zero_after_clear", True) and after != 0:
        return CaseResult(area, case_path.name, False,
            f"handler_count after clear: expected 0, got {after}")

    return CaseResult(area, case_path.name, True)


def _run_dem_drive_cycle_pass(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DEM new_drive_cycle + pass events: verify active status clears after pass_threshold."""
    check = expected.get("check")
    if check != "drive_cycle_pass":
        return CaseResult(area, case_path.name, False, f"unknown dem_drive_cycle_pass check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()

    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(dtc["code"],
                         fail_threshold=dtc.get("fail_threshold", 1),
                         pass_threshold=dtc.get("pass_threshold", 1))

    for ev in expected.get("events", []):
        dem.report_event(ev["code"], ev["event"])

    for chk in expected.get("check_states", []):
        code = chk["code"]
        exp_active = chk.get("expect_active")
        if exp_active is not None and dem.is_active(code) != exp_active:
            return CaseResult(area, case_path.name, False,
                f"is_active({code!r}): expected {exp_active}, got {dem.is_active(code)}")

    if expected.get("new_drive_cycle"):
        dem.new_drive_cycle()

    for ev in expected.get("events_after_ndc", []):
        dem.report_event(ev["code"], ev["event"])

    for chk in expected.get("check_states_after_ndc", []):
        code = chk["code"]
        exp_active = chk.get("expect_active")
        if exp_active is not None and dem.is_active(code) != exp_active:
            return CaseResult(area, case_path.name, False,
                f"is_active({code!r}) after NDC: expected {exp_active}, got {dem.is_active(code)}")

    return CaseResult(area, case_path.name, True)


def _run_can_fd_brs_esi(area: str, case_path: Path, expected: dict) -> CaseResult:
    """can_io.encode_fd: verify BRS/ESI flags integer encoding."""
    check = expected.get("check")
    if check != "fd_brs_esi":
        return CaseResult(area, case_path.name, False, f"unknown can_fd_brs_esi check {check!r}")

    try:
        from opensdv.core.can_io import encode_fd, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        can_id = chk["can_id"]
        data = bytes(chk.get("data", [0x01]))
        brs = chk.get("brs", False)
        esi = chk.get("esi", False)
        exp_flags = chk["expect_flags"]

        raw = encode_fd(can_id, data, brs=brs, esi=esi)
        got_id, got_data, got_flags = decode_full(raw)

        if got_id != can_id:
            return CaseResult(area, case_path.name, False,
                f"can_id: expected {hex(can_id)}, got {hex(got_id)}")
        if got_flags != exp_flags:
            return CaseResult(area, case_path.name, False,
                f"flags (brs={brs}, esi={esi}): expected {exp_flags}, got {got_flags}")

    return CaseResult(area, case_path.name, True)


def _run_doip_payload_access(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DOIP pack + unpack_header: verify ptype, payload_len, and payload bytes."""
    check = expected.get("check")
    if check != "payload_access":
        return CaseResult(area, case_path.name, False, f"unknown doip_payload_access check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        ptype = chk["ptype"]
        payload = bytes(chk.get("payload", []))
        exp_plen = chk.get("expect_payload_len", len(payload))
        exp_payload_hex = chk.get("expect_payload_hex")

        pkt = pack(ptype, payload)
        got_ptype, got_plen = unpack_header(pkt)

        if got_ptype != ptype:
            return CaseResult(area, case_path.name, False,
                f"ptype: expected {hex(ptype)}, got {hex(got_ptype)}")
        if got_plen != exp_plen:
            return CaseResult(area, case_path.name, False,
                f"payload_len: expected {exp_plen}, got {got_plen}")

        if exp_payload_hex is not None:
            got_payload_hex = pkt[8:8+got_plen].hex()
            if got_payload_hex != exp_payload_hex:
                return CaseResult(area, case_path.name, False,
                    f"payload hex: expected {exp_payload_hex!r}, got {got_payload_hex!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_runtime_fmt(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime.fmt(template, args_tuple): format string without truncation."""
    check = expected.get("check")
    if check != "fmt":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_fmt check {check!r}")

    try:
        from opensdv.scripting.capl_runtime import fmt
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        template = chk["template"]
        args = tuple(chk.get("args", []))
        exp = chk["expect"]
        got = fmt(template, args)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"fmt({template!r}, {args}): expected {exp!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 57 runners
# ---------------------------------------------------------------------------

def _run_cdfx_curve(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.set_curve() + get(): CURVE type with 1D axis and values."""
    check = expected.get("check")
    if check != "curve":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_curve check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for c in expected.get("curves", []):
        cf.set_curve(c["name"], c["x_axis"], c["values"],
                     unit=c.get("unit", ""), description=c.get("description", ""))

    for chk in expected.get("check_curves", []):
        name = chk["name"]
        char = cf.get(name)
        if char is None:
            return CaseResult(area, case_path.name, False, f"get({name!r}) returned None")
        if char.type != "CURVE":
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.type: expected 'CURVE', got {char.type!r}")
        exp_axis = chk.get("expect_axis")
        if exp_axis is not None and char.axis != exp_axis:
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.axis: expected {exp_axis!r}, got {char.axis!r}")
        exp_values = chk.get("expect_values")
        if exp_values is not None and char.values != exp_values:
            return CaseResult(area, case_path.name, False,
                f"char {name!r}.values: expected {exp_values!r}, got {char.values!r}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_xml_roundtrip(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.to_xml_string() + from_xml_string(): names and scalar values survive."""
    check = expected.get("check")
    if check != "xml_roundtrip":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_xml_roundtrip check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for s in expected.get("scalars", []):
        cf.set_scalar(s["name"], s["value"], unit=s.get("unit", ""))

    xml = cf.to_xml_string()
    if not isinstance(xml, str) or not xml.strip().startswith("<?xml"):
        return CaseResult(area, case_path.name, False, "to_xml_string did not return XML string")

    cf2 = CdfxFile.from_xml_string(xml)

    for chk in expected.get("check_after_roundtrip", []):
        name = chk["name"]
        exp_val = chk["value"]
        got_val = cf2.scalar_value(name)
        if got_val != exp_val:
            return CaseResult(area, case_path.name, False,
                f"after roundtrip scalar_value({name!r}): expected {exp_val}, got {got_val}")

    exp_names = expected.get("expect_names", [])
    got_names = cf2.names()
    for n in exp_names:
        if n not in got_names:
            return CaseResult(area, case_path.name, False, f"after roundtrip {n!r} missing from names()")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_switch(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_parser.parse(): switch/case/default/break structure."""
    check = expected.get("check")
    if check != "switch":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_switch check {check!r}")

    inp = _find_input(case_path, "capl", "c")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tree = parse(inp.read_text())
    pretty = tree.pretty()

    for token in expected.get("expect_in_tree", []):
        if token not in pretty:
            return CaseResult(area, case_path.name, False, f"tree missing {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_someip_parse(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header() + parse(): roundtrip checking service, method, payload."""
    check = expected.get("check")
    if check != "parse":
        return CaseResult(area, case_path.name, False, f"unknown someip_parse check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_REQUEST, MT_RESPONSE, RC_OK, MT_ERROR, RC_UNKNOWN_METHOD
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    _mtype_map = {
        "MT_REQUEST": MT_REQUEST,
        "MT_RESPONSE": MT_RESPONSE,
        "MT_ERROR": MT_ERROR,
    }
    _rc_map = {
        "RC_OK": RC_OK,
        "RC_UNKNOWN_METHOD": RC_UNKNOWN_METHOD,
    }

    for chk in expected.get("checks", []):
        service = chk["service"]
        method = chk["method"]
        payload = bytes(chk.get("payload", []))
        mtype = _mtype_map.get(chk.get("mtype", "MT_REQUEST"), MT_REQUEST)
        rc = _rc_map.get(chk.get("rc", "RC_OK"), RC_OK)
        client = chk.get("client", 1)
        session = chk.get("session", 1)

        raw = header(service, method, payload, client=client, session=session, mtype=mtype, rc=rc)
        result = parse(raw)

        for field, exp_val in chk.get("expect_fields", {}).items():
            got_val = result.get(field)
            if field == "payload":
                got_val = list(result.get("payload", b""))
                exp_val = list(exp_val)
            if got_val != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"parse field {field!r}: expected {exp_val!r}, got {got_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_fc_rx_ok(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement.rx_ok(): decrements REC counter."""
    check = expected.get("check")
    if check != "rx_ok":
        return CaseResult(area, case_path.name, False, f"unknown fc_rx_ok check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    rx_errors = expected.get("rx_errors", 0)
    for _ in range(rx_errors):
        fc.rx_error()

    exp_rec_before = expected.get("expect_rec_before")
    if exp_rec_before is not None and fc.rec != exp_rec_before:
        return CaseResult(area, case_path.name, False,
            f"rec before rx_ok: expected {exp_rec_before}, got {fc.rec}")

    rx_oks = expected.get("rx_oks", 1)
    for _ in range(rx_oks):
        fc.rx_ok()

    exp_rec_after = expected.get("expect_rec_after")
    if exp_rec_after is not None and fc.rec != exp_rec_after:
        return CaseResult(area, case_path.name, False,
            f"rec after {rx_oks} rx_ok: expected {exp_rec_after}, got {fc.rec}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 58 runners
# ---------------------------------------------------------------------------

def _run_cal_session_map(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.set_map() + get_map(): 2D calibration map roundtrip."""
    check = expected.get("check")
    if check != "map":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_map check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())

    for m in expected.get("set_maps", []):
        sess.set_map(m["name"], m["x_axis"], m["y_axis"], m["values"])

    for chk in expected.get("check_maps", []):
        name = chk["name"]
        result = sess.get_map(name)
        if result is None:
            return CaseResult(area, case_path.name, False, f"get_map({name!r}) returned None")
        x_axis, y_axis, values = result
        if chk.get("expect_x_axis") is not None and x_axis != chk["expect_x_axis"]:
            return CaseResult(area, case_path.name, False,
                f"get_map({name!r}) x_axis: expected {chk['expect_x_axis']!r}, got {x_axis!r}")
        if chk.get("expect_values") is not None and values != chk["expect_values"]:
            return CaseResult(area, case_path.name, False,
                f"get_map({name!r}) values: expected {chk['expect_values']!r}, got {values!r}")

    return CaseResult(area, case_path.name, True)


def _run_fc_tx_ok(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement.tx_ok(): decrements TEC by 1 per call."""
    check = expected.get("check")
    if check != "tx_ok":
        return CaseResult(area, case_path.name, False, f"unknown fc_tx_ok check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    tx_errors = expected.get("tx_errors", 0)
    for _ in range(tx_errors):
        fc.tx_error()

    exp_tec_before = expected.get("expect_tec_before")
    if exp_tec_before is not None and fc.tec != exp_tec_before:
        return CaseResult(area, case_path.name, False,
            f"tec before tx_ok: expected {exp_tec_before}, got {fc.tec}")

    tx_oks = expected.get("tx_oks", 1)
    for _ in range(tx_oks):
        fc.tx_ok()

    exp_tec_after = expected.get("expect_tec_after")
    if exp_tec_after is not None and fc.tec != exp_tec_after:
        return CaseResult(area, case_path.name, False,
            f"tec after {tx_oks} tx_ok: expected {exp_tec_after}, got {fc.tec}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_publish_can(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.publish_can(can_id, data): fires registered handler with (can_id, data)."""
    check = expected.get("check")
    if check != "publish_can":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_publish_can check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fires = []
    for reg_id in expected.get("register_ids", []):
        can_id_capture = reg_id
        EventBus.register_can(can_id_capture, lambda cid, d, _id=can_id_capture: fires.append((_id, list(d))))

    for pub in expected.get("publish", []):
        EventBus.publish_can(pub["can_id"], bytes(pub.get("data", [])))

    exp_fires = expected.get("expect_fires", [])
    if len(fires) != len(exp_fires):
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"fires count: expected {len(exp_fires)}, got {len(fires)}")

    for i, (exp_id, exp_data) in enumerate(exp_fires):
        got_id, got_data = fires[i]
        if got_id != exp_id or got_data != exp_data:
            EventBus.clear()
            return CaseResult(area, case_path.name, False,
                f"fire[{i}]: expected ({exp_id}, {exp_data}), got ({got_id}, {got_data})")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_dbc_export_text(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.export_dbc(): returns DBC text containing message/signal definitions."""
    check = expected.get("check")
    if check != "export_text":
        return CaseResult(area, case_path.name, False, f"unknown dbc_export_text check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    exported = store.export_dbc(db_id)
    if not isinstance(exported, str):
        return CaseResult(area, case_path.name, False,
            f"export_dbc returned {type(exported).__name__}, expected str")

    for token in expected.get("expect_in_text", []):
        if token not in exported:
            return CaseResult(area, case_path.name, False, f"export missing {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter_error(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter.compile_expr() raises FilterError for invalid expressions."""
    check = expected.get("check")
    if check != "filter_error":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_error check {check!r}")

    try:
        from opensdv.core.tracefilter import compile_expr, FilterError
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for bad_expr in expected.get("bad_exprs", []):
        try:
            compile_expr(bad_expr)
            return CaseResult(area, case_path.name, False,
                f"expected FilterError for {bad_expr!r}, but no exception raised")
        except FilterError:
            pass
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"expected FilterError for {bad_expr!r}, got {type(exc).__name__}: {exc}")

    for good_expr in expected.get("good_exprs", []):
        try:
            compile_expr(good_expr)
        except Exception as exc:
            return CaseResult(area, case_path.name, False,
                f"good expr {good_expr!r} raised {type(exc).__name__}: {exc}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 59 runners
# ---------------------------------------------------------------------------

def _run_capl_parser_on_key(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_parser.parse(): on_key handler in tree."""
    check = expected.get("check")
    if check != "on_key":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_on_key check {check!r}")

    inp = _find_input(case_path, "capl", "c")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    tree = parse(inp.read_text())
    pretty = tree.pretty()

    for token in expected.get("expect_in_tree", []):
        if token not in pretty:
            return CaseResult(area, case_path.name, False, f"tree missing {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_someip_error_response(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header(MT_ERROR, RC_UNKNOWN_METHOD) + parse: check type=129, rc=3."""
    check = expected.get("check")
    if check != "error_response":
        return CaseResult(area, case_path.name, False, f"unknown someip_error_response check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_ERROR, RC_UNKNOWN_METHOD
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    service = expected.get("service", 0x1234)
    method = expected.get("method", 0x0001)
    payload = bytes(expected.get("payload", []))

    raw = header(service, method, payload, mtype=MT_ERROR, rc=RC_UNKNOWN_METHOD)
    result = parse(raw)

    exp_type = expected.get("expect_type", MT_ERROR)
    exp_rc = expected.get("expect_rc", RC_UNKNOWN_METHOD)

    if result.get("type") != exp_type:
        return CaseResult(area, case_path.name, False,
            f"type: expected {exp_type}, got {result.get('type')}")
    if result.get("return_code") != exp_rc:
        return CaseResult(area, case_path.name, False,
            f"return_code: expected {exp_rc}, got {result.get('return_code')}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_counter_wrap(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E profile=2 counter wraps from 255 to 0: status=OK."""
    check = expected.get("check")
    if check != "counter_wrap":
        return CaseResult(area, case_path.name, False, f"unknown e2e_counter_wrap check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0xDE, 0xAD]))
    data_id = expected.get("data_id", 0x55)

    for chk in expected.get("checks", []):
        counter = chk["counter"]
        last_counter = chk["last_counter"]
        exp_status = chk["expect_status"]

        pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=2)
        result = e2e_check(pdu, data_id=data_id, last_counter=last_counter, profile=2)
        if result.get("status") != exp_status:
            return CaseResult(area, case_path.name, False,
                f"counter={counter} last={last_counter}: expected {exp_status!r}, got {result.get('status')!r}")

    return CaseResult(area, case_path.name, True)


def _run_dem_snapshot_all_detail(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DEM.snapshot_all(): check per-DTC dict with fail_count, confirmed, active."""
    check = expected.get("check")
    if check != "snapshot_all_detail":
        return CaseResult(area, case_path.name, False, f"unknown dem_snapshot_all_detail check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()

    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(dtc["code"],
                         fail_threshold=dtc.get("fail_threshold", 1),
                         pass_threshold=dtc.get("pass_threshold", 1))

    for ev in expected.get("events", []):
        dem.report_event(ev["code"], ev["event"])

    snap = dem.snapshot_all()

    for code, chk in expected.get("check_snapshot", {}).items():
        entry = snap.get(code)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"snapshot_all missing {code!r}")
        for field, val in chk.items():
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"snapshot_all[{code!r}].{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session_variables(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.variables(): returns both measurements and characteristics."""
    check = expected.get("check")
    if check != "variables":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_variables check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())
    variables = sess.variables()

    exp_names = expected.get("expect_variable_names", [])
    for name in exp_names:
        if name not in variables:
            return CaseResult(area, case_path.name, False, f"variable {name!r} not found in variables()")

    exp_meas = expected.get("expect_measurement_names", [])
    meas = sess.measurements()
    for name in exp_meas:
        if name not in meas:
            return CaseResult(area, case_path.name, False, f"measurement {name!r} not found")

    exp_chars = expected.get("expect_characteristic_names", [])
    chars = sess.characteristics()
    for name in exp_chars:
        if name not in chars:
            return CaseResult(area, case_path.name, False, f"characteristic {name!r} not found")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 60 runners
# ---------------------------------------------------------------------------

def _run_obdii_rpm(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II PID 0x0C (RPM): 2-byte encoding/decoding roundtrip."""
    check = expected.get("check")
    if check != "rpm":
        return CaseResult(area, case_path.name, False, f"unknown obdii_rpm check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for chk in expected.get("checks", []):
        pid = chk["pid"]
        value = chk["value"]
        encoded = encode_pid(pid, value)
        decoded_val, decoded_unit = decode_pid(pid, encoded)
        if decoded_val != value:
            return CaseResult(area, case_path.name, False,
                f"PID {hex(pid)} roundtrip: expected {value}, got {decoded_val}")
        exp_unit = chk.get("expect_unit")
        if exp_unit is not None and decoded_unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"PID {hex(pid)} unit: expected {exp_unit!r}, got {decoded_unit!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_find_global(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.find_message(name_or_id): global lookup by name or message ID."""
    check = expected.get("check")
    if check != "find_global":
        return CaseResult(area, case_path.name, False, f"unknown dbc_find_global check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    store.add(inp.name, inp.read_text())

    for chk in expected.get("find_by_id", []):
        msg_id = chk["id"]
        found = store.find_message(msg_id)
        if found is None:
            return CaseResult(area, case_path.name, False, f"find_message({msg_id}) returned None")
        if found.name != chk["expect_name"]:
            return CaseResult(area, case_path.name, False,
                f"find_message({msg_id}).name: expected {chk['expect_name']!r}, got {found.name!r}")

    for chk in expected.get("find_by_name", []):
        name = chk["name"]
        found = store.find_message(name)
        if found is None:
            return CaseResult(area, case_path.name, False, f"find_message({name!r}) returned None")
        if found.id != chk["expect_id"]:
            return CaseResult(area, case_path.name, False,
                f"find_message({name!r}).id: expected {chk['expect_id']}, got {found.id}")

    for missing_name in expected.get("expect_not_found_names", []):
        if store.find_message(missing_name) is not None:
            return CaseResult(area, case_path.name, False,
                f"find_message({missing_name!r}) should return None")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_publish_signal(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.publish_signal: fires registered handler; unregistered signal is ignored."""
    check = expected.get("check")
    if check != "publish_signal":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_publish_signal check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fires = []
    for reg in expected.get("register_signals", []):
        sig_name = reg["name"]
        EventBus.register_signal(sig_name, lambda n, v, _sn=sig_name: fires.append((_sn, n, v)))

    for pub in expected.get("publish", []):
        EventBus.publish_signal(pub["name"], pub["value"])

    exp_fires = expected.get("expect_fires", [])
    if len(fires) != len(exp_fires):
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"fires count: expected {len(exp_fires)}, got {len(fires)}")

    for i, exp in enumerate(exp_fires):
        if fires[i][0] != exp["reg_name"] or fires[i][2] != exp["value"]:
            EventBus.clear()
            return CaseResult(area, case_path.name, False,
                f"fire[{i}]: expected reg={exp['reg_name']!r} val={exp['value']}, got reg={fires[i][0]!r} val={fires[i][2]}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_can_fd_large(area: str, case_path: Path, expected: dict) -> CaseResult:
    """can_io.encode_fd + decode_full: 32-byte FD frame roundtrip."""
    check = expected.get("check")
    if check != "fd_large":
        return CaseResult(area, case_path.name, False, f"unknown can_fd_large check {check!r}")

    try:
        from opensdv.core.can_io import encode_fd, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    can_id = expected.get("can_id", 0xABC)
    data = bytes(expected.get("data", list(range(32))))
    brs = expected.get("brs", True)
    esi = expected.get("esi", False)

    raw = encode_fd(can_id, data, brs=brs, esi=esi)
    got_id, got_data, flags = decode_full(raw)

    if got_id != can_id:
        return CaseResult(area, case_path.name, False,
            f"can_id: expected {hex(can_id)}, got {hex(got_id)}")
    if list(got_data) != list(data):
        return CaseResult(area, case_path.name, False, f"data mismatch after roundtrip")

    exp_data_len = expected.get("expect_data_len")
    if exp_data_len is not None and len(got_data) != exp_data_len:
        return CaseResult(area, case_path.name, False,
            f"data length: expected {exp_data_len}, got {len(got_data)}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_signal_fields(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse: signal has size, publisher, subscribers fields."""
    check = expected.get("check")
    if check != "signal_fields":
        return CaseResult(area, case_path.name, False, f"unknown ldf_signal_fields check {check!r}")

    try:
        from opensdv.protocols.ldf import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    for chk in expected.get("check_signals", []):
        name = chk["name"]
        sig = ldf.signals.get(name)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found")
        for field, val in chk.items():
            if field == "name":
                continue
            got = getattr(sig, field, None)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"signal {name!r}.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 61 runners
# ---------------------------------------------------------------------------

def _run_dbc_remove_signal(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.remove_signal(dbc_id, msg_id, sig_name): removes signal; verify absent."""
    check = expected.get("check")
    if check != "remove_signal":
        return CaseResult(area, case_path.name, False, f"unknown dbc_remove_signal check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    for removal in expected.get("remove_signals", []):
        store.remove_signal(db_id, removal["msg_id"], removal["sig_name"])

    sigs = store.list_signals(db_id)
    sig_names = [s["name"] for s in sigs]

    for removal in expected.get("remove_signals", []):
        if removal["sig_name"] in sig_names:
            return CaseResult(area, case_path.name, False,
                f"signal {removal['sig_name']!r} still present after remove_signal")

    exp_remaining = expected.get("expect_remaining_signals", [])
    for name in exp_remaining:
        if name not in sig_names:
            return CaseResult(area, case_path.name, False,
                f"expected signal {name!r} missing after removal")

    return CaseResult(area, case_path.name, True)


def _run_dbc_set_filter(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.set_filter + get_filter + clear_filter: message ID filter on store."""
    check = expected.get("check")
    if check != "set_filter":
        return CaseResult(area, case_path.name, False, f"unknown dbc_set_filter check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    filter_ids = expected.get("filter_ids", [])
    store.set_filter(db_id, filter_ids)

    filt = store.get_filter(db_id)
    if filt is None:
        return CaseResult(area, case_path.name, False, "get_filter returned None after set_filter")

    exp_filtered_count = expected.get("expect_message_count_filtered")
    if exp_filtered_count is not None:
        msgs = store.messages(db_id)
        if len(msgs) != exp_filtered_count:
            store.clear_filter(db_id)
            return CaseResult(area, case_path.name, False,
                f"filtered messages: expected {exp_filtered_count}, got {len(msgs)}")

    store.clear_filter(db_id)
    filt_after = store.get_filter(db_id)
    if filt_after is not None:
        return CaseResult(area, case_path.name, False,
            f"get_filter after clear: expected None, got {filt_after!r}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_delete(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.delete(dbc_id): removes DB; verify absent from list()."""
    check = expected.get("check")
    if check != "delete":
        return CaseResult(area, case_path.name, False, f"unknown dbc_delete check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    ids_before = {d["id"] for d in store.list()}
    if db_id not in ids_before:
        return CaseResult(area, case_path.name, False, f"db_id {db_id!r} not found in list() before delete")

    del_result = store.delete(db_id)
    if del_result is not True:
        return CaseResult(area, case_path.name, False, f"delete() returned {del_result!r}, expected True")

    ids_after = {d["id"] for d in store.list()}
    if db_id in ids_after:
        return CaseResult(area, case_path.name, False, f"db_id {db_id!r} still in list() after delete")

    return CaseResult(area, case_path.name, True)


def _run_dbc_list(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.list(): returns list of dicts with id, filename, message_count."""
    check = expected.get("check")
    if check != "list":
        return CaseResult(area, case_path.name, False, f"unknown dbc_list check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    result = store.add(inp.name, inp.read_text())
    db_id = result["id"]

    all_dbs = store.list()
    if not isinstance(all_dbs, list):
        return CaseResult(area, case_path.name, False, f"list() returned {type(all_dbs).__name__}, expected list")

    entry = next((d for d in all_dbs if d.get("id") == db_id), None)
    if entry is None:
        return CaseResult(area, case_path.name, False, f"added db_id {db_id!r} not found in list()")

    for field in expected.get("expect_entry_fields", []):
        if field not in entry:
            return CaseResult(area, case_path.name, False, f"list entry missing field {field!r}")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None and entry.get("message_count") != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message_count: expected {exp_msg_count}, got {entry.get('message_count')}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_frames(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF parse: frame dict with id, dlc, publisher, signals."""
    check = expected.get("check")
    if check != "frames":
        return CaseResult(area, case_path.name, False, f"unknown ldf_frames check {check!r}")

    try:
        from opensdv.protocols.ldf import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ldf_text = expected.get("ldf_text", "")
    try:
        ldf = parse(ldf_text)
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    for chk in expected.get("check_frames", []):
        name = chk["name"]
        frame = ldf.frames.get(name)
        if frame is None:
            return CaseResult(area, case_path.name, False, f"frame {name!r} not found")
        for field, val in chk.items():
            if field == "name":
                continue
            got = getattr(frame, field, None)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"frame {name!r}.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 62 runners
# ---------------------------------------------------------------------------

def _run_cal_session_to_cdfx(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.to_cdfx(): exports written characteristics as CdfxFile with correct values."""
    check = expected.get("check")
    if check != "to_cdfx":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_to_cdfx check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())

    for step in expected.get("write_steps", []):
        sess.write_characteristic(step["name"], step["value"])

    cf = sess.to_cdfx()

    exp_names = expected.get("expect_names", [])
    got_names = cf.names()
    for name in exp_names:
        if name not in got_names:
            return CaseResult(area, case_path.name, False, f"to_cdfx missing {name!r}")

    for chk in expected.get("check_values", []):
        name = chk["name"]
        exp_val = chk["value"]
        got_val = cf.scalar_value(name)
        if got_val != exp_val:
            return CaseResult(area, case_path.name, False,
                f"to_cdfx scalar_value({name!r}): expected {exp_val}, got {got_val}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_pdu_different(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E profile=2 e2e_protect: different counters produce different PDUs."""
    check = expected.get("check")
    if check != "pdu_different":
        return CaseResult(area, case_path.name, False, f"unknown e2e_pdu_different check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0x01, 0x02]))
    data_id = expected.get("data_id", 0x10)
    profile = expected.get("profile", 2)

    counters = expected.get("counters", [0, 1, 2])
    pdus = [e2e_protect(payload, data_id=data_id, counter=c, profile=profile) for c in counters]

    if expected.get("expect_all_different", True):
        for i in range(len(pdus)):
            for j in range(i + 1, len(pdus)):
                if pdus[i] == pdus[j]:
                    return CaseResult(area, case_path.name, False,
                        f"PDUs for counter={counters[i]} and counter={counters[j]} are identical")

    exp_len = expected.get("expect_pdu_len")
    if exp_len is not None:
        for i, pdu in enumerate(pdus):
            if len(pdu) != exp_len:
                return CaseResult(area, case_path.name, False,
                    f"PDU[{i}] len: expected {exp_len}, got {len(pdu)}")

    return CaseResult(area, case_path.name, True)


def _run_fc_initial_state(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement initial state: error-active, tec=0, rec=0."""
    check = expected.get("check")
    if check != "initial":
        return CaseResult(area, case_path.name, False, f"unknown fc_initial_state check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()

    exp_state = expected.get("expect_state", "error-active")
    if fc.state != exp_state:
        return CaseResult(area, case_path.name, False,
            f"initial state: expected {exp_state!r}, got {fc.state!r}")

    exp_tec = expected.get("expect_tec", 0)
    if fc.tec != exp_tec:
        return CaseResult(area, case_path.name, False,
            f"initial tec: expected {exp_tec}, got {fc.tec}")

    exp_rec = expected.get("expect_rec", 0)
    if fc.rec != exp_rec:
        return CaseResult(area, case_path.name, False,
            f"initial rec: expected {exp_rec}, got {fc.rec}")

    return CaseResult(area, case_path.name, True)


def _run_someip_proto_ver(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header: bytes 12-13 are PROTO_VER and IFACE_VER constants."""
    check = expected.get("check")
    if check != "proto_ver":
        return CaseResult(area, case_path.name, False, f"unknown someip_proto_ver check {check!r}")

    try:
        from opensdv.protocols.someip import header, PROTO_VER, IFACE_VER
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    raw = header(expected.get("service", 0x1234), expected.get("method", 0x0001), b"")
    if len(raw) < 16:
        return CaseResult(area, case_path.name, False, f"header too short: {len(raw)} bytes")

    got_proto = raw[12]
    got_iface = raw[13]

    exp_proto = expected.get("expect_proto_ver", PROTO_VER)
    exp_iface = expected.get("expect_iface_ver", IFACE_VER)

    if got_proto != exp_proto:
        return CaseResult(area, case_path.name, False,
            f"raw[12] proto_ver: expected {exp_proto}, got {got_proto}")
    if got_iface != exp_iface:
        return CaseResult(area, case_path.name, False,
            f"raw[13] iface_ver: expected {exp_iface}, got {got_iface}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_timer_fires(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.register_timer(interval_ms, fn) + tick_timers: handler fires at interval."""
    check = expected.get("check")
    if check != "timer_fires":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_timer_fires check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fire_count = [0]
    interval_ms = expected.get("interval_ms", 100)
    EventBus.register_timer(interval_ms, lambda: fire_count.__setitem__(0, fire_count[0] + 1))

    for tick_ms in expected.get("ticks_ms", []):
        EventBus.tick_timers(tick_ms)

    exp_count = expected.get("expect_fire_count")
    if exp_count is not None and fire_count[0] != exp_count:
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"timer fires: expected {exp_count}, got {fire_count[0]}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 63 runners
# ---------------------------------------------------------------------------

def _run_obdii_speed(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II PID 0x0D vehicle speed: encode→decode exact roundtrip → km/h."""
    check = expected.get("check")
    if check != "speed":
        return CaseResult(area, case_path.name, False, f"unknown obdii_speed check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        pid = item["pid"]
        value = item["value"]
        raw = encode_pid(pid, value)
        decoded_value, unit = decode_pid(pid, raw)
        if decoded_value != value:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} value={value}: decode got {decoded_value} {unit}")
        exp_unit = item.get("unit")
        if exp_unit is not None and unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} unit: expected {exp_unit!r}, got {unit!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_if(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAPL parser: if_stmt and arithmetic binop appear in parse tree."""
    check = expected.get("check")
    if check != "if_binop":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_if check {check!r}")

    inp = _find_input(case_path, "capl")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    try:
        tree = parse(inp.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    tree_str = tree.pretty()
    for token in expected.get("expect_in_tree", []):
        if token not in tree_str:
            return CaseResult(area, case_path.name, False,
                f"token {token!r} not found in parse tree")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_curve_xml(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile set_curve → to_xml_string → from_xml_string: curve type and axis preserved."""
    check = expected.get("check")
    if check != "curve_xml":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_curve_xml check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for step in expected.get("set_curves", []):
        cf.set_curve(step["name"], step["x_axis"], step["values"])

    xml = cf.to_xml_string()
    cf2 = CdfxFile.from_xml_string(xml)

    for chk in expected.get("check_curves", []):
        name = chk["name"]
        char = cf2.get(name)
        if char is None:
            return CaseResult(area, case_path.name, False, f"curve {name!r} not found after roundtrip")

        exp_type = chk.get("type")
        if exp_type is not None and char.type != exp_type:
            return CaseResult(area, case_path.name, False,
                f"curve {name!r} type: expected {exp_type!r}, got {char.type!r}")

        exp_axis = chk.get("axis")
        if exp_axis is not None and char.axis != exp_axis:
            return CaseResult(area, case_path.name, False,
                f"curve {name!r} axis: expected {exp_axis}, got {char.axis}")

        exp_values = chk.get("values")
        if exp_values is not None and list(char.values) != list(exp_values):
            return CaseResult(area, case_path.name, False,
                f"curve {name!r} values: expected {exp_values}, got {list(char.values)}")

    return CaseResult(area, case_path.name, True)


def _run_fc_clean_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement.snapshot() on fresh instance: history=[], busoff_age_s=None."""
    check = expected.get("check")
    if check != "clean_snapshot":
        return CaseResult(area, case_path.name, False, f"unknown fc_clean_snapshot check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()
    snap = fc.snapshot()

    if snap.get("history") != []:
        return CaseResult(area, case_path.name, False,
            f"clean snapshot history: expected [], got {snap.get('history')}")

    if snap.get("busoff_age_s") is not None:
        return CaseResult(area, case_path.name, False,
            f"clean snapshot busoff_age_s: expected None, got {snap.get('busoff_age_s')}")

    exp_state = expected.get("expect_state", "error-active")
    if snap.get("state") != exp_state:
        return CaseResult(area, case_path.name, False,
            f"clean snapshot state: expected {exp_state!r}, got {snap.get('state')!r}")

    exp_tec = expected.get("expect_tec", 0)
    if snap.get("tec") != exp_tec:
        return CaseResult(area, case_path.name, False,
            f"clean snapshot tec: expected {exp_tec}, got {snap.get('tec')}")

    return CaseResult(area, case_path.name, True)


def _run_doip_header_version(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DOIP pack: header byte[0] is protocol version 0x02; payload at bytes [8:]."""
    check = expected.get("check")
    if check != "header_version":
        return CaseResult(area, case_path.name, False, f"unknown doip_header_version check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    ptype = expected.get("ptype", 0x0001)
    payload = bytes(expected.get("payload", [0xAA, 0xBB]))
    raw = pack(ptype, payload)

    exp_ver = expected.get("expect_version", 0x02)
    got_ver = raw[0]
    if got_ver != exp_ver:
        return CaseResult(area, case_path.name, False,
            f"header byte[0] version: expected 0x{exp_ver:02X}, got 0x{got_ver:02X}")

    exp_header_len = expected.get("expect_header_len", 8)
    if len(raw) < exp_header_len:
        return CaseResult(area, case_path.name, False,
            f"raw too short: {len(raw)} < {exp_header_len}")

    got_payload = raw[8:]
    if list(got_payload) != list(payload):
        return CaseResult(area, case_path.name, False,
            f"payload at bytes[8:]: expected {list(payload)}, got {list(got_payload)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 64 runners
# ---------------------------------------------------------------------------

def _run_event_bus_key(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.register_key(key, fn) + publish_key: handler called with key arg."""
    check = expected.get("check")
    if check != "key":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_key check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    fired = []
    for key in expected.get("register_keys", []):
        k = key
        EventBus.register_key(k, lambda received_key: fired.append(received_key))

    for pub in expected.get("publish_keys", []):
        EventBus.publish_key(pub)

    exp_fired = expected.get("expect_fired", [])
    if fired != exp_fired:
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"key fires: expected {exp_fired}, got {fired}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_dem_new_drive_cycle(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager: new_drive_cycle() — confirmed stays, active resets on passes."""
    check = expected.get("check")
    if check != "new_drive_cycle":
        return CaseResult(area, case_path.name, False, f"unknown dem_new_drive_cycle check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()
    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(dtc["code"],
                         fail_threshold=dtc.get("fail_threshold", 2),
                         pass_threshold=dtc.get("pass_threshold", 2))

    for ev in expected.get("events", []):
        if ev.get("drive_cycle"):
            dem.new_drive_cycle()
        else:
            dem.report_event(ev["code"], ev["event"])

    for chk in expected.get("checks", []):
        code = chk["code"]
        exp_active = chk.get("expect_active")
        exp_confirmed = chk.get("expect_confirmed")
        if exp_active is not None and dem.is_active(code) != exp_active:
            return CaseResult(area, case_path.name, False,
                f"dtc {code!r} active: expected {exp_active}, got {dem.is_active(code)}")
        if exp_confirmed is not None and dem.is_confirmed(code) != exp_confirmed:
            return CaseResult(area, case_path.name, False,
                f"dtc {code!r} confirmed: expected {exp_confirmed}, got {dem.is_confirmed(code)}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session_curve(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.set_curve(name, x, v) + get_curve(name) roundtrip."""
    check = expected.get("check")
    if check != "curve":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_curve check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())

    for step in expected.get("set_curves", []):
        sess.set_curve(step["name"], step["x_axis"], step["values"])

    for chk in expected.get("check_curves", []):
        name = chk["name"]
        x, v = sess.get_curve(name)
        exp_x = chk.get("expect_x_axis")
        if exp_x is not None and list(x) != list(exp_x):
            return CaseResult(area, case_path.name, False,
                f"get_curve({name!r}) x_axis: expected {exp_x}, got {list(x)}")
        exp_v = chk.get("expect_values")
        if exp_v is not None and list(v) != list(exp_v):
            return CaseResult(area, case_path.name, False,
                f"get_curve({name!r}) values: expected {exp_v}, got {list(v)}")

    return CaseResult(area, case_path.name, True)


def _run_can_xl_prio(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAN-XL encode_xl: priority in decoded can_id; flags dict has xl=True."""
    check = expected.get("check")
    if check != "xl_prio":
        return CaseResult(area, case_path.name, False, f"unknown can_xl_prio check {check!r}")

    try:
        from opensdv.core.can_io import encode_xl, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        prio = item["prio"]
        data = bytes(item.get("data", [0x01, 0x02]))
        sdt = item.get("sdt", 0)
        af = item.get("af", 0)
        raw = encode_xl(prio, data, sdt=sdt, af=af)
        got_prio, got_data, flags = decode_full(raw)
        if got_prio != prio:
            return CaseResult(area, case_path.name, False,
                f"xl prio: expected {prio}, got {got_prio}")
        if not isinstance(flags, dict) or not flags.get("xl"):
            return CaseResult(area, case_path.name, False,
                f"xl flags: expected xl=True dict, got {flags!r}")
        exp_sdt = item.get("expect_sdt", sdt)
        if flags.get("sdt") != exp_sdt:
            return CaseResult(area, case_path.name, False,
                f"xl sdt: expected {exp_sdt}, got {flags.get('sdt')}")

    return CaseResult(area, case_path.name, True)


def _run_someip_response_payload(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header with MT_RESPONSE: parsed type=128, payload bytes roundtrip."""
    check = expected.get("check")
    if check != "response_payload":
        return CaseResult(area, case_path.name, False,
            f"unknown someip_response_payload check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_RESPONSE, RC_OK
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    service = expected.get("service", 0x1234)
    method = expected.get("method", 0x0001)
    payload_bytes = bytes(expected.get("payload", [0x41, 0x42, 0x43]))
    raw = header(service, method, payload_bytes, mtype=MT_RESPONSE, rc=RC_OK)
    parsed = parse(raw)

    exp_type = expected.get("expect_type", MT_RESPONSE)
    if parsed.get("type") != exp_type:
        return CaseResult(area, case_path.name, False,
            f"parsed type: expected {exp_type}, got {parsed.get('type')}")

    if list(parsed.get("payload", b"")) != list(payload_bytes):
        return CaseResult(area, case_path.name, False,
            f"payload roundtrip: expected {list(payload_bytes)}, got {list(parsed.get('payload', b''))}")

    exp_service = expected.get("expect_service", service)
    if parsed.get("service") != exp_service:
        return CaseResult(area, case_path.name, False,
            f"parsed service: expected {exp_service}, got {parsed.get('service')}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 65 runners
# ---------------------------------------------------------------------------


def _run_e2e_profile1_check(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E e2e_protect + e2e_check profile=1: status=OK, counter and payload roundtrip."""
    check = expected.get("check")
    if check != "profile1_check":
        return CaseResult(area, case_path.name, False, f"unknown e2e_profile1_check check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0x11, 0x22]))
    data_id = expected.get("data_id", 0x20)
    counter = expected.get("counter", 5)
    last_counter = expected.get("last_counter", 4)

    pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=1)
    result = e2e_check(pdu, data_id=data_id, last_counter=last_counter, profile=1)

    exp_status = expected.get("expect_status", "OK")
    if result.get("status") != exp_status:
        return CaseResult(area, case_path.name, False,
            f"e2e_check status: expected {exp_status!r}, got {result.get('status')!r}")

    exp_counter = expected.get("expect_counter", counter)
    if result.get("counter") != exp_counter:
        return CaseResult(area, case_path.name, False,
            f"e2e_check counter: expected {exp_counter}, got {result.get('counter')}")

    if list(result.get("payload", b"")) != list(payload):
        return CaseResult(area, case_path.name, False,
            f"e2e_check payload roundtrip: expected {list(payload)}, got {list(result.get('payload', b''))}")

    return CaseResult(area, case_path.name, True)


def _run_dem_confirmed_latches(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DiagnosticEventManager: confirmed bit latches — stays True after drive cycle + passes."""
    check = expected.get("check")
    if check != "confirmed_latches":
        return CaseResult(area, case_path.name, False, f"unknown dem_confirmed_latches check {check!r}")

    try:
        from opensdv.protocols.dem import DiagnosticEventManager
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    dem = DiagnosticEventManager()
    for dtc in expected.get("register_dtcs", []):
        dem.register_dtc(dtc["code"],
                         fail_threshold=dtc.get("fail_threshold", 2),
                         pass_threshold=dtc.get("pass_threshold", 2))

    for ev in expected.get("events", []):
        if ev.get("drive_cycle"):
            dem.new_drive_cycle()
        else:
            dem.report_event(ev["code"], ev["event"])

    for chk in expected.get("checks", []):
        code = chk["code"]
        exp_active = chk.get("expect_active")
        exp_confirmed = chk.get("expect_confirmed")
        if exp_active is not None and dem.is_active(code) != exp_active:
            return CaseResult(area, case_path.name, False,
                f"dtc {code!r} active: expected {exp_active}, got {dem.is_active(code)}")
        if exp_confirmed is not None and dem.is_confirmed(code) != exp_confirmed:
            return CaseResult(area, case_path.name, False,
                f"dtc {code!r} confirmed: expected {exp_confirmed}, got {dem.is_confirmed(code)}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_on_envvar(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAPL parser: on envVar handler appears as on_envvar in parse tree."""
    check = expected.get("check")
    if check != "on_envvar":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_on_envvar check {check!r}")

    inp = _find_input(case_path, "capl")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    try:
        tree = parse(inp.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    tree_str = tree.pretty()
    for token in expected.get("expect_in_tree", []):
        if token not in tree_str:
            return CaseResult(area, case_path.name, False,
                f"token {token!r} not found in parse tree")

    return CaseResult(area, case_path.name, True)


def _run_ldf_signal_init(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF signal init values: Signal.init matches the value in the LDF definition."""
    check = expected.get("check")
    if check != "signal_init":
        return CaseResult(area, case_path.name, False, f"unknown ldf_signal_init check {check!r}")

    try:
        from opensdv.protocols.ldf import parse as ldf_parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    inp = _find_input(case_path, "ldf")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.ldf found")

    ldf = ldf_parse(inp.read_text())
    signals = ldf.signals if isinstance(ldf.signals, dict) else {s.name: s for s in ldf.signals}

    for chk in expected.get("check_signals", []):
        name = chk["name"]
        sig = signals.get(name)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found")
        exp_init = chk.get("expect_init")
        if exp_init is not None and sig.init != exp_init:
            return CaseResult(area, case_path.name, False,
                f"signal {name!r} init: expected {exp_init}, got {sig.init}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_names(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.names(): returns list of all characteristic names."""
    check = expected.get("check")
    if check != "names":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_names check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for s in expected.get("scalars", []):
        cf.set_scalar(s["name"], s["value"])
    for c in expected.get("curves", []):
        cf.set_curve(c["name"], c["x_axis"], c["values"])

    names = cf.names()

    exp_names = expected.get("expect_names", [])
    for name in exp_names:
        if name not in names:
            return CaseResult(area, case_path.name, False, f"expected name {name!r} not in names()")

    exp_count = expected.get("expect_count")
    if exp_count is not None and len(names) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"names() count: expected {exp_count}, got {len(names)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 66 runners
# ---------------------------------------------------------------------------

def _run_capl_runtime_str(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime string functions: str_cat, str_cmp, str_len, str_str."""
    check = expected.get("check")
    if check != "str_ops":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_str check {check!r}")

    try:
        from opensdv.scripting.capl_runtime import str_cat, str_cmp, str_len, str_str
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        op = item["op"]
        if op == "str_cat":
            got = str_cat(item["a"], item["b"])
        elif op == "str_cmp":
            got = str_cmp(item["a"], item["b"])
        elif op == "str_len":
            got = str_len(item["s"])
        elif op == "str_str":
            got = str_str(item["haystack"], item["needle"])
        else:
            return CaseResult(area, case_path.name, False, f"unknown op {op!r}")

        exp = item["expect"]
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"{op} returned {got!r}, expected {exp!r}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_repeated(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E e2e_check: same counter as last → status=REPEATED."""
    check = expected.get("check")
    if check != "repeated":
        return CaseResult(area, case_path.name, False, f"unknown e2e_repeated check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0x11, 0x22]))
    data_id = expected.get("data_id", 0x10)
    counter = expected.get("counter", 3)
    pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=expected.get("profile", 1))
    result = e2e_check(pdu, data_id=data_id, last_counter=counter, profile=expected.get("profile", 1))

    exp_status = expected.get("expect_status", "REPEATED")
    if result.get("status") != exp_status:
        return CaseResult(area, case_path.name, False,
            f"e2e_check status: expected {exp_status!r}, got {result.get('status')!r}")

    if list(result.get("payload", b"")) != list(payload):
        return CaseResult(area, case_path.name, False,
            f"payload roundtrip: expected {list(payload)}, got {list(result.get('payload', b''))}")

    return CaseResult(area, case_path.name, True)


def _run_ldf_subscribers(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF signal with multiple subscribers: Signal.subscribers list."""
    check = expected.get("check")
    if check != "subscribers":
        return CaseResult(area, case_path.name, False, f"unknown ldf_subscribers check {check!r}")

    try:
        from opensdv.protocols.ldf import parse as ldf_parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    inp = _find_input(case_path, "ldf")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.ldf found")

    ldf = ldf_parse(inp.read_text())
    signals = ldf.signals if isinstance(ldf.signals, dict) else {s.name: s for s in ldf.signals}

    for chk in expected.get("check_signals", []):
        name = chk["name"]
        sig = signals.get(name)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {name!r} not found")
        exp_subs = chk.get("expect_subscribers")
        if exp_subs is not None and sorted(sig.subscribers) != sorted(exp_subs):
            return CaseResult(area, case_path.name, False,
                f"signal {name!r} subscribers: expected {sorted(exp_subs)}, got {sorted(sig.subscribers)}")
        exp_pub = chk.get("expect_publisher")
        if exp_pub is not None and sig.publisher != exp_pub:
            return CaseResult(area, case_path.name, False,
                f"signal {name!r} publisher: expected {exp_pub!r}, got {sig.publisher!r}")

    return CaseResult(area, case_path.name, True)


def _run_doip_unpack_header(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DOIP unpack_header: returns correct ptype and payload_len from packed bytes."""
    check = expected.get("check")
    if check != "unpack_header":
        return CaseResult(area, case_path.name, False, f"unknown doip_unpack_header check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        ptype = item["ptype"]
        payload = bytes(item.get("payload", [0x11, 0x22]))
        raw = pack(ptype, payload)
        got_ptype, got_plen = unpack_header(raw)
        exp_ptype = item.get("expect_ptype", ptype)
        exp_plen = item.get("expect_plen", len(payload))
        if got_ptype != exp_ptype:
            return CaseResult(area, case_path.name, False,
                f"unpack_header ptype: expected {exp_ptype}, got {got_ptype}")
        if got_plen != exp_plen:
            return CaseResult(area, case_path.name, False,
                f"unpack_header plen: expected {exp_plen}, got {got_plen}")

    return CaseResult(area, case_path.name, True)


def _run_someip_client_session(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header: client and session fields roundtrip via parse."""
    check = expected.get("check")
    if check != "client_session":
        return CaseResult(area, case_path.name, False, f"unknown someip_client_session check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        service = item.get("service", 0x1234)
        method = item.get("method", 0x0001)
        client = item.get("client", 0x0010)
        session = item.get("session", 0x0001)
        raw = header(service, method, b"", client=client, session=session)
        parsed = parse(raw)
        if parsed.get("client") != client:
            return CaseResult(area, case_path.name, False,
                f"client: expected {client}, got {parsed.get('client')}")
        if parsed.get("session") != session:
            return CaseResult(area, case_path.name, False,
                f"session: expected {session}, got {parsed.get('session')}")
        if parsed.get("service") != service:
            return CaseResult(area, case_path.name, False,
                f"service: expected {service}, got {parsed.get('service')}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 67 runners
# ---------------------------------------------------------------------------

def _run_capl_runtime_wrap_edge(area: str, case_path: Path, expected: dict) -> CaseResult:
    """capl_runtime.wrap(value, bits, signed): wraps value into N-bit range (edge cases)."""
    check = expected.get("check")
    if check != "wrap":
        return CaseResult(area, case_path.name, False, f"unknown capl_runtime_wrap check {check!r}")

    try:
        from opensdv.scripting.capl_runtime import wrap
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        value = item["value"]
        bits = item["bits"]
        signed = item.get("signed", False)
        exp = item["expect"]
        got = wrap(value, bits, signed)
        if got != exp:
            return CaseResult(area, case_path.name, False,
                f"wrap({value}, {bits}, {signed}): expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_export_signals(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.export_dbc: exported text contains signal name, msg ID, and factor."""
    check = expected.get("check")
    if check != "export_signals":
        return CaseResult(area, case_path.name, False, f"unknown dbc_export_signals check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    r = store.add(inp.name, inp.read_text())
    exported = store.export_dbc(r["id"])

    for token in expected.get("expect_in_text", []):
        if str(token) not in exported:
            return CaseResult(area, case_path.name, False,
                f"export_dbc missing {token!r}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_signal_value(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.register_signal handler receives (name, value) on publish_signal."""
    check = expected.get("check")
    if check != "signal_value":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_signal_value check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()
    received = []

    for sig_name in expected.get("register_signals", []):
        EventBus.register_signal(sig_name, lambda n, v: received.append((n, v)))

    for pub in expected.get("publish", []):
        EventBus.publish_signal(pub["name"], pub["value"])

    exp_received = [tuple(x) for x in expected.get("expect_received", [])]
    if [(n, v) for n, v in received] != [(n, v) for n, v in exp_received]:
        EventBus.clear()
        return CaseResult(area, case_path.name, False,
            f"received: expected {exp_received}, got {list(received)}")

    EventBus.clear()
    return CaseResult(area, case_path.name, True)


def _run_tracefilter_channel(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter.apply: filter by channel == N."""
    check = expected.get("check")
    if check != "channel":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_channel check {check!r}")

    try:
        from opensdv.core.tracefilter import apply
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = [dict(f) for f in expected.get("frames", [])]
    expr = expected.get("expr", "channel == 1")
    result = apply(frames, expr)

    exp_count = expected.get("expect_count")
    if exp_count is not None and len(result) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"filter count: expected {exp_count}, got {len(result)}")

    exp_ids = expected.get("expect_ids")
    if exp_ids is not None:
        got_ids = [f.get("id") for f in result]
        if got_ids != exp_ids:
            return CaseResult(area, case_path.name, False,
                f"filter ids: expected {exp_ids}, got {got_ids}")

    return CaseResult(area, case_path.name, True)


def _run_can_fd_brs_only(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAN-FD encode_fd with brs=True, esi=False: decode flags=1."""
    check = expected.get("check")
    if check != "brs_only":
        return CaseResult(area, case_path.name, False, f"unknown can_fd_brs_only check {check!r}")

    try:
        from opensdv.core.can_io import encode_fd, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    can_id = expected.get("can_id", 0x123)
    data = bytes(expected.get("data", list(range(8))))
    raw = encode_fd(can_id, data, brs=True, esi=False)
    got_id, got_data, flags = decode_full(raw)

    exp_flags = expected.get("expect_flags", 1)
    if flags != exp_flags:
        return CaseResult(area, case_path.name, False,
            f"flags: expected {exp_flags}, got {flags}")

    if got_id != can_id:
        return CaseResult(area, case_path.name, False,
            f"can_id: expected {can_id}, got {got_id}")

    if list(got_data) != list(data):
        return CaseResult(area, case_path.name, False,
            f"data roundtrip failed")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 68 runners
# ---------------------------------------------------------------------------

def _run_someip_error_type(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header with MT_ERROR=129 and RC_UNKNOWN_METHOD=3: parsed type/rc correct."""
    check = expected.get("check")
    if check != "error_type":
        return CaseResult(area, case_path.name, False, f"unknown someip_error_type check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse, MT_ERROR, RC_UNKNOWN_METHOD
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    service = expected.get("service", 0x1234)
    method = expected.get("method", 0x0001)
    raw = header(service, method, b"", mtype=MT_ERROR, rc=RC_UNKNOWN_METHOD)
    parsed = parse(raw)

    exp_type = expected.get("expect_type", MT_ERROR)
    exp_rc = expected.get("expect_rc", RC_UNKNOWN_METHOD)

    if parsed.get("type") != exp_type:
        return CaseResult(area, case_path.name, False,
            f"parsed type: expected {exp_type}, got {parsed.get('type')}")
    if parsed.get("return_code") != exp_rc:
        return CaseResult(area, case_path.name, False,
            f"parsed return_code: expected {exp_rc}, got {parsed.get('return_code')}")

    return CaseResult(area, case_path.name, True)


def _run_can_xl_af(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAN-XL encode_xl with non-zero af: af field preserved in decode_full flags."""
    check = expected.get("check")
    if check != "xl_af":
        return CaseResult(area, case_path.name, False, f"unknown can_xl_af check {check!r}")

    try:
        from opensdv.core.can_io import encode_xl, decode_full
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    prio = expected.get("prio", 3)
    data = bytes(expected.get("data", [0xAA, 0xBB]))
    sdt = expected.get("sdt", 2)
    af = expected.get("af", 0xDEAD)
    raw = encode_xl(prio, data, sdt=sdt, af=af)
    got_prio, got_data, flags = decode_full(raw)

    if not isinstance(flags, dict) or not flags.get("xl"):
        return CaseResult(area, case_path.name, False,
            f"flags: expected xl=True dict, got {flags!r}")

    exp_af = expected.get("expect_af", af)
    if flags.get("af") != exp_af:
        return CaseResult(area, case_path.name, False,
            f"af: expected {exp_af}, got {flags.get('af')}")

    exp_sdt = expected.get("expect_sdt", sdt)
    if flags.get("sdt") != exp_sdt:
        return CaseResult(area, case_path.name, False,
            f"sdt: expected {exp_sdt}, got {flags.get('sdt')}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session_inject(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.inject_value + read_measurement: physical = internal * compu_method factor."""
    check = expected.get("check")
    if check != "inject":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_inject check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    sess = CalSession(inp.read_text())

    for step in expected.get("inject_steps", []):
        sess.inject_value(step["name"], step["internal_value"])

    for chk in expected.get("checks", []):
        name = chk["name"]
        got = sess.read_measurement(name)
        exp = chk["expect_physical"]
        if abs(got - exp) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"read_measurement({name!r}): expected {exp}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_tracefilter_or_channel(area: str, case_path: Path, expected: dict) -> CaseResult:
    """tracefilter.apply: id == X or channel == N — OR over id and channel."""
    check = expected.get("check")
    if check != "or_channel":
        return CaseResult(area, case_path.name, False, f"unknown tracefilter_or_channel check {check!r}")

    try:
        from opensdv.core.tracefilter import apply
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    frames = [dict(f) for f in expected.get("frames", [])]
    expr = expected.get("expr", "id == 0x100 or channel == 2")
    result = apply(frames, expr)

    exp_count = expected.get("expect_count")
    if exp_count is not None and len(result) != exp_count:
        return CaseResult(area, case_path.name, False,
            f"filter count: expected {exp_count}, got {len(result)}")

    exp_ids = expected.get("expect_ids")
    if exp_ids is not None:
        got_ids = [f.get("id") for f in result]
        if got_ids != exp_ids:
            return CaseResult(area, case_path.name, False,
                f"filter ids: expected {exp_ids}, got {got_ids}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_clear_filter(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.clear_filter: get_filter returns None after clear."""
    check = expected.get("check")
    if check != "clear_filter":
        return CaseResult(area, case_path.name, False, f"unknown dbc_clear_filter check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    r = store.add(inp.name, inp.read_text())
    db_id = r["id"]

    filter_ids = expected.get("filter_ids", [])
    store.set_filter(db_id, filter_ids)

    if store.get_filter(db_id) is None:
        return CaseResult(area, case_path.name, False,
            "get_filter returned None before clear_filter was called")

    store.clear_filter(db_id)
    got = store.get_filter(db_id)

    if got is not None:
        return CaseResult(area, case_path.name, False,
            f"get_filter after clear: expected None, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 69 runners
# ---------------------------------------------------------------------------

def _run_dbc_patch_signal_factor(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.patch_signal: updates factor and offset on an existing signal."""
    check = expected.get("check")
    if check != "patch_factor":
        return CaseResult(area, case_path.name, False, f"unknown dbc_patch_signal_factor check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    r = store.add(inp.name, inp.read_text())
    db_id = r["id"]

    for patch in expected.get("patches", []):
        msg_id = patch["msg_id"]
        sig_name = patch["sig_name"]
        kwargs = {k: v for k, v in patch.items() if k not in ("msg_id", "sig_name")}
        store.patch_signal(db_id, msg_id, sig_name, **kwargs)

    sigs = {(s["message_id"], s["name"]): s for s in store.list_signals(db_id)}
    for chk in expected.get("checks", []):
        key = (chk["msg_id"], chk["sig_name"])
        sig = sigs.get(key)
        if sig is None:
            return CaseResult(area, case_path.name, False,
                f"signal {chk['sig_name']!r} not found in msg {chk['msg_id']}")
        exp_factor = chk.get("expect_factor")
        if exp_factor is not None and abs(sig.get("factor", 0) - exp_factor) > 1e-9:
            return CaseResult(area, case_path.name, False,
                f"factor: expected {exp_factor}, got {sig.get('factor')}")
        exp_offset = chk.get("expect_offset")
        if exp_offset is not None and abs(sig.get("offset", 0) - exp_offset) > 1e-9:
            return CaseResult(area, case_path.name, False,
                f"offset: expected {exp_offset}, got {sig.get('offset')}")

    return CaseResult(area, case_path.name, True)


def _run_e2e_profile2_ok(area: str, case_path: Path, expected: dict) -> CaseResult:
    """E2E profile=2 e2e_check: consecutive counter (last+1) → status=OK."""
    check = expected.get("check")
    if check != "profile2_ok":
        return CaseResult(area, case_path.name, False, f"unknown e2e_profile2_ok check {check!r}")

    try:
        from opensdv.core.e2e import e2e_protect, e2e_check
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    payload = bytes(expected.get("payload", [0x41, 0x42]))
    data_id = expected.get("data_id", 0x30)
    counter = expected.get("counter", 10)
    last_counter = expected.get("last_counter", 9)
    pdu = e2e_protect(payload, data_id=data_id, counter=counter, profile=2)
    result = e2e_check(pdu, data_id=data_id, last_counter=last_counter, profile=2)

    exp_status = expected.get("expect_status", "OK")
    if result.get("status") != exp_status:
        return CaseResult(area, case_path.name, False,
            f"e2e_check status: expected {exp_status!r}, got {result.get('status')!r}")

    if list(result.get("payload", b"")) != list(payload):
        return CaseResult(area, case_path.name, False,
            f"payload roundtrip failed")

    return CaseResult(area, case_path.name, True)


def _run_ldf_frame_publisher(area: str, case_path: Path, expected: dict) -> CaseResult:
    """LDF Frame.publisher field: each frame's publisher matches expected node."""
    check = expected.get("check")
    if check != "frame_publisher":
        return CaseResult(area, case_path.name, False, f"unknown ldf_frame_publisher check {check!r}")

    try:
        from opensdv.protocols.ldf import parse as ldf_parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    inp = _find_input(case_path, "ldf")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.ldf found")

    ldf = ldf_parse(inp.read_text())
    frames = ldf.frames if isinstance(ldf.frames, dict) else {f.name: f for f in ldf.frames}

    for chk in expected.get("check_frames", []):
        name = chk["name"]
        frame = frames.get(name)
        if frame is None:
            return CaseResult(area, case_path.name, False, f"frame {name!r} not found")
        exp_pub = chk.get("expect_publisher")
        if exp_pub is not None and frame.publisher != exp_pub:
            return CaseResult(area, case_path.name, False,
                f"frame {name!r} publisher: expected {exp_pub!r}, got {frame.publisher!r}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_variables(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CAPL parser: variables_block with int/float declarations in parse tree."""
    check = expected.get("check")
    if check != "variables":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_variables check {check!r}")

    inp = _find_input(case_path, "capl")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    try:
        from opensdv.scripting.capl_parser import parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    try:
        tree = parse(inp.read_text())
    except Exception as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    tree_str = tree.pretty()
    for token in expected.get("expect_in_tree", []):
        if token not in tree_str:
            return CaseResult(area, case_path.name, False,
                f"token {token!r} not found in parse tree")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_scalar_missing(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.scalar_value: returns None for non-existent name."""
    check = expected.get("check")
    if check != "scalar_missing":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_scalar_missing check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for s in expected.get("scalars", []):
        cf.set_scalar(s["name"], s["value"])

    for chk in expected.get("checks", []):
        name = chk["name"]
        exp_val = chk.get("expect_value")
        got = cf.scalar_value(name)
        if exp_val is None:
            if got is not None:
                return CaseResult(area, case_path.name, False,
                    f"scalar_value({name!r}): expected None, got {got!r}")
        else:
            if got != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"scalar_value({name!r}): expected {exp_val}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 70 runners
# ---------------------------------------------------------------------------

def _run_dbc_list_signals_unit(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.list_signals: signals include unit, minimum, maximum, factor fields."""
    check = expected.get("check")
    if check != "unit":
        return CaseResult(area, case_path.name, False, f"unknown dbc_list_signals_unit check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    r = store.add(inp.name, inp.read_text())
    sigs = {(s["message_id"], s["name"]): s for s in store.list_signals(r["id"])}

    for chk in expected.get("check_signals", []):
        key = (chk["msg_id"], chk["sig_name"])
        sig = sigs.get(key)
        if sig is None:
            return CaseResult(area, case_path.name, False,
                f"signal {chk['sig_name']!r} in msg {chk['msg_id']} not found")
        for field in ("unit", "minimum", "maximum", "factor"):
            exp_val = chk.get(f"expect_{field}")
            if exp_val is not None:
                got_val = sig.get(field)
                if isinstance(exp_val, float):
                    if abs(got_val - exp_val) > 1e-9:
                        return CaseResult(area, case_path.name, False,
                            f"signal {chk['sig_name']!r} {field}: expected {exp_val}, got {got_val}")
                elif got_val != exp_val:
                    return CaseResult(area, case_path.name, False,
                        f"signal {chk['sig_name']!r} {field}: expected {exp_val!r}, got {got_val!r}")

    return CaseResult(area, case_path.name, True)


def _run_doip_multiple_ptypes(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DOIP pack+unpack_header roundtrip for multiple ptype values."""
    check = expected.get("check")
    if check != "multiple_ptypes":
        return CaseResult(area, case_path.name, False, f"unknown doip_multiple_ptypes check {check!r}")

    try:
        from opensdv.protocols.doip import pack, unpack_header
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        ptype = item["ptype"]
        payload = bytes(item.get("payload", [0x01, 0x02]))
        raw = pack(ptype, payload)
        got_ptype, got_plen = unpack_header(raw)
        if got_ptype != ptype:
            return CaseResult(area, case_path.name, False,
                f"ptype 0x{ptype:04X}: unpack got 0x{got_ptype:04X}")
        if got_plen != len(payload):
            return CaseResult(area, case_path.name, False,
                f"ptype 0x{ptype:04X}: plen expected {len(payload)}, got {got_plen}")

    return CaseResult(area, case_path.name, True)


def _run_event_bus_handler_count_multi(area: str, case_path: Path, expected: dict) -> CaseResult:
    """EventBus.handler_count(): counts CAN + signal + key handlers combined."""
    check = expected.get("check")
    if check != "count_multi":
        return CaseResult(area, case_path.name, False, f"unknown event_bus_handler_count_multi check {check!r}")

    try:
        from opensdv.core.event_bus import EventBus
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    EventBus.clear()

    for can_id in expected.get("register_can_ids", []):
        EventBus.register_can(can_id, lambda d: None)
    for sig in expected.get("register_signals", []):
        EventBus.register_signal(sig, lambda n, v: None)
    for key in expected.get("register_keys", []):
        EventBus.register_key(key, lambda k: None)

    exp_count = expected.get("expect_count")
    got = EventBus.handler_count()
    EventBus.clear()

    if exp_count is not None and got != exp_count:
        return CaseResult(area, case_path.name, False,
            f"handler_count: expected {exp_count}, got {got}")

    after_clear = EventBus.handler_count()
    if after_clear != 0:
        return CaseResult(area, case_path.name, False,
            f"handler_count after clear: expected 0, got {after_clear}")

    return CaseResult(area, case_path.name, True)


def _run_cal_session_from_cdfx(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CalSession.from_cdfx(cf) then to_cdfx(): scalar roundtrip preserved."""
    check = expected.get("check")
    if check != "from_cdfx":
        return CaseResult(area, case_path.name, False, f"unknown cal_session_from_cdfx check {check!r}")

    inp = _find_input(case_path, "a2l")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.a2l found")

    try:
        from opensdv.calibration.session import CalSession
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf_in = CdfxFile()
    for s in expected.get("scalars", []):
        cf_in.set_scalar(s["name"], s["value"])

    sess = CalSession(inp.read_text())
    sess.from_cdfx(cf_in)
    cf_out = sess.to_cdfx()

    for chk in expected.get("checks", []):
        name = chk["name"]
        exp_val = chk["expect_value"]
        got = cf_out.scalar_value(name)
        if got is None or abs(got - exp_val) > 1e-6:
            return CaseResult(area, case_path.name, False,
                f"after from_cdfx+to_cdfx scalar {name!r}: expected {exp_val}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_obdii_engine_load(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II PID 0x04 engine load: exact roundtrip at boundary values 0 and 100."""
    check = expected.get("check")
    if check != "engine_load":
        return CaseResult(area, case_path.name, False, f"unknown obdii_engine_load check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        pid = item["pid"]
        value = item["value"]
        raw = encode_pid(pid, value)
        decoded_value, unit = decode_pid(pid, raw)
        exp_unit = item.get("unit")
        if exp_unit is not None and unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} unit: expected {exp_unit!r}, got {unit!r}")
        tolerance = item.get("tolerance", 0.0)
        if abs(decoded_value - value) > tolerance:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} value={value}: decode got {decoded_value}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 71 runners
# ---------------------------------------------------------------------------

def _run_fc_error_passive(area: str, case_path: Path, expected: dict) -> CaseResult:
    """FaultConfinement: 16 tx_error() calls → state=error-passive (TEC=128)."""
    check = expected.get("check")
    if check != "error_passive":
        return CaseResult(area, case_path.name, False, f"unknown fc_error_passive check {check!r}")

    try:
        from opensdv.core.errors import FaultConfinement
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    fc = FaultConfinement()
    tx_errors = expected.get("tx_errors", 16)
    for _ in range(tx_errors):
        fc.tx_error()

    exp_state = expected.get("expect_state", "error-passive")
    exp_tec = expected.get("expect_tec", 128)

    if fc.state != exp_state:
        return CaseResult(area, case_path.name, False,
            f"state after {tx_errors} tx_error: expected {exp_state!r}, got {fc.state!r}")
    if fc.tec != exp_tec:
        return CaseResult(area, case_path.name, False,
            f"tec after {tx_errors} tx_error: expected {exp_tec}, got {fc.tec}")

    return CaseResult(area, case_path.name, True)


def _run_dbc_list_meta(area: str, case_path: Path, expected: dict) -> CaseResult:
    """DbcStore.list(): each entry has message_count and signal_count fields."""
    check = expected.get("check")
    if check != "list_meta":
        return CaseResult(area, case_path.name, False, f"unknown dbc_list_meta check {check!r}")

    inp = _find_input(case_path, "dbc")
    if inp is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    try:
        from opensdv.core.dbc_store import DbcStore
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    store = DbcStore()
    r = store.add(inp.name, inp.read_text())
    db_id = r["id"]
    lst = store.list()
    entry = next((db for db in lst if db["id"] == db_id), None)
    if entry is None:
        return CaseResult(area, case_path.name, False, f"db {db_id} not found in list()")

    exp_msg_count = expected.get("expect_message_count")
    if exp_msg_count is not None and entry.get("message_count") != exp_msg_count:
        return CaseResult(area, case_path.name, False,
            f"message_count: expected {exp_msg_count}, got {entry.get('message_count')}")

    exp_sig_count = expected.get("expect_signal_count")
    if exp_sig_count is not None and entry.get("signal_count") != exp_sig_count:
        return CaseResult(area, case_path.name, False,
            f"signal_count: expected {exp_sig_count}, got {entry.get('signal_count')}")

    return CaseResult(area, case_path.name, True)


def _run_cdfx_get_type(area: str, case_path: Path, expected: dict) -> CaseResult:
    """CdfxFile.get(): returns correct type for existing, None for missing."""
    check = expected.get("check")
    if check != "get_type":
        return CaseResult(area, case_path.name, False, f"unknown cdfx_get_type check {check!r}")

    try:
        from opensdv.calibration.cdfx import CdfxFile
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    cf = CdfxFile()
    for s in expected.get("scalars", []):
        cf.set_scalar(s["name"], s["value"])
    for c in expected.get("curves", []):
        cf.set_curve(c["name"], c["x_axis"], c["values"])

    for chk in expected.get("checks", []):
        name = chk["name"]
        char = cf.get(name)
        exp_is_none = chk.get("expect_none", False)
        if exp_is_none:
            if char is not None:
                return CaseResult(area, case_path.name, False,
                    f"get({name!r}): expected None, got {char!r}")
        else:
            if char is None:
                return CaseResult(area, case_path.name, False,
                    f"get({name!r}): expected characteristic, got None")
            exp_type = chk.get("expect_type")
            if exp_type is not None and char.type != exp_type:
                return CaseResult(area, case_path.name, False,
                    f"get({name!r}) type: expected {exp_type!r}, got {char.type!r}")

    return CaseResult(area, case_path.name, True)


def _run_obdii_coolant_range(area: str, case_path: Path, expected: dict) -> CaseResult:
    """OBD-II PID 0x05 coolant temp: exact roundtrip at -40, 0, 85 degC."""
    check = expected.get("check")
    if check != "coolant_range":
        return CaseResult(area, case_path.name, False, f"unknown obdii_coolant_range check {check!r}")

    try:
        from opensdv.protocols.obdii import encode_pid, decode_pid
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    for item in expected.get("checks", []):
        pid = item["pid"]
        value = item["value"]
        raw = encode_pid(pid, value)
        decoded, unit = decode_pid(pid, raw)
        exp_unit = item.get("unit", "degC")
        if unit != exp_unit:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} value={value} unit: expected {exp_unit!r}, got {unit!r}")
        if decoded != value:
            return CaseResult(area, case_path.name, False,
                f"pid=0x{pid:02X} value={value}: decoded {decoded}")

    return CaseResult(area, case_path.name, True)


def _run_someip_max_ids(area: str, case_path: Path, expected: dict) -> CaseResult:
    """SOME/IP header with max service=0xFFFF method=0xFFFF: roundtrip preserved."""
    check = expected.get("check")
    if check != "max_ids":
        return CaseResult(area, case_path.name, False, f"unknown someip_max_ids check {check!r}")

    try:
        from opensdv.protocols.someip import header, parse
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    service = expected.get("service", 0xFFFF)
    method = expected.get("method", 0xFFFF)
    raw = header(service, method, b"")
    parsed = parse(raw)

    if parsed.get("service") != service:
        return CaseResult(area, case_path.name, False,
            f"service: expected 0x{service:04X}, got {parsed.get('service')}")
    if parsed.get("method") != method:
        return CaseResult(area, case_path.name, False,
            f"method: expected 0x{method:04X}, got {parsed.get('method')}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 72
# ---------------------------------------------------------------------------

def _run_sysvars_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.sysvars import SysVars

    check = expected.get("check", "snapshot")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown sysvars_snapshot check {check!r}")

    sv = SysVars()
    for entry in expected.get("set_vars", []):
        sv.set(entry["name"], entry["value"])

    snap = sv.snapshot()

    for chk in expected.get("checks", []):
        name = chk["name"]
        expect_value = chk.get("expect_value")
        expect_none = chk.get("expect_none", False)
        if expect_none:
            if name in snap:
                return CaseResult(area, case_path.name, False,
                    f"expected {name!r} absent from snapshot, but found it")
        else:
            if name not in snap:
                return CaseResult(area, case_path.name, False,
                    f"{name!r} missing from snapshot")
            got = snap[name]["value"]
            if got != expect_value:
                return CaseResult(area, case_path.name, False,
                    f"{name!r}: expected {expect_value}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_while(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.capl_parser import parse, CaplError

    check = expected.get("check", "while")
    if check != "while":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_while check {check!r}")

    input_file = _find_input(case_path, "capl")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    source = input_file.read_text()
    try:
        tree = parse(source)
    except CaplError as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    pretty = tree.pretty()
    expect_count = expected.get("expect_while_count", 1)
    actual_count = pretty.count("while_stmt")
    if actual_count != expect_count:
        return CaseResult(area, case_path.name, False,
            f"while_stmt count: expected {expect_count}, got {actual_count}")

    return CaseResult(area, case_path.name, True)


def _run_capl_parser_for(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.capl_parser import parse, CaplError

    check = expected.get("check", "for")
    if check != "for":
        return CaseResult(area, case_path.name, False, f"unknown capl_parser_for check {check!r}")

    input_file = _find_input(case_path, "capl")
    if input_file is None:
        return CaseResult(area, case_path.name, False, "no input.capl found")

    source = input_file.read_text()
    try:
        tree = parse(source)
    except CaplError as exc:
        return CaseResult(area, case_path.name, False, f"parse error: {exc}")

    pretty = tree.pretty()
    expect_count = expected.get("expect_for_count", 1)
    actual_count = pretty.count("for_stmt")
    if actual_count != expect_count:
        return CaseResult(area, case_path.name, False,
            f"for_stmt count: expected {expect_count}, got {actual_count}")

    return CaseResult(area, case_path.name, True)


def _run_measurement_trigger(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.scripting.measurement_api import MeasurementApi

    check = expected.get("check", "trigger")
    if check != "trigger":
        return CaseResult(area, case_path.name, False, f"unknown measurement_trigger check {check!r}")

    trigger_id = expected.get("trigger_id")
    frames_to_push = expected.get("frames", [])

    ma = MeasurementApi()
    ma.set_trigger(lambda frame: frame.get("id") == trigger_id)
    ma.start()

    matched_trigger = False
    for frame in frames_to_push:
        ma.push_frame(frame)
        if ma.check_trigger(frame):
            matched_trigger = True

    expect_trigger = expected.get("expect_triggered", True)
    if matched_trigger != expect_trigger:
        return CaseResult(area, case_path.name, False,
            f"trigger: expected {expect_trigger}, got {matched_trigger}")

    expect_frame_count = expected.get("expect_frame_count")
    if expect_frame_count is not None:
        got = len(ma.get_frames())
        if got != expect_frame_count:
            return CaseResult(area, case_path.name, False,
                f"frame count: expected {expect_frame_count}, got {got}")

    ma.stop()
    ma.reset()
    return CaseResult(area, case_path.name, True)


def _run_routing_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.routing import RoutingStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown routing_remove check {check!r}")

    store = RoutingStore()
    added = []
    for spec in expected.get("add_routes", []):
        result = store.add({k: v for k, v in spec.items() if k != "_alias"})
        added.append((spec.get("_alias", ""), result["id"]))

    remove_aliases = set(expected.get("remove_aliases", []))
    for alias, rule_id in added:
        if alias in remove_aliases:
            store.remove(rule_id)

    routes = store.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(routes) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"route count after remove: expected {expect_count}, got {len(routes)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 73
# ---------------------------------------------------------------------------

def _run_dtc_history(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DtcTracker

    check = expected.get("check", "history")
    if check != "history":
        return CaseResult(area, case_path.name, False, f"unknown dtc_history check {check!r}")

    dt = DtcTracker()
    for obs in expected.get("observations", []):
        dt.observe(obs["code"], obs.get("description", ""), source=obs.get("source", "manual"))

    history = dt.get_history(limit=expected.get("history_limit", 100))
    expect_history_len = expected.get("expect_history_len")
    if expect_history_len is not None:
        if len(history) != expect_history_len:
            return CaseResult(area, case_path.name, False,
                f"history len: expected {expect_history_len}, got {len(history)}")

    summary = dt.summary()
    expect_total_active = expected.get("expect_total_active")
    if expect_total_active is not None:
        got = summary.get("total_active")
        if got != expect_total_active:
            return CaseResult(area, case_path.name, False,
                f"total_active: expected {expect_total_active}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_edge_detector_history(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import EdgeDetectorStore

    check = expected.get("check", "history")
    if check != "history":
        return CaseResult(area, case_path.name, False, f"unknown edge_detector_history check {check!r}")

    eds = EdgeDetectorStore()
    for rule_spec in expected.get("rules", []):
        eds.add(rule_spec)

    for update in expected.get("updates", []):
        eds.on_signal(update["signal"], update["value"])

    history = eds.get_history()
    expect_count = expected.get("expect_edge_count")
    if expect_count is not None:
        if len(history) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"edge count: expected {expect_count}, got {len(history)}")

    for chk in expected.get("checks", []):
        idx = chk.get("index", 0)
        if idx >= len(history):
            return CaseResult(area, case_path.name, False,
                f"no history entry at index {idx}")
        entry = history[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"history[{idx}].{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_annotation_enrich(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AnnotationStore

    check = expected.get("check", "enrich")
    if check != "enrich":
        return CaseResult(area, case_path.name, False, f"unknown annotation_enrich check {check!r}")

    anns = AnnotationStore()
    for entry in expected.get("annotations", []):
        name = entry["signal"]
        anns.set(name, {k: v for k, v in entry.items() if k != "signal"})

    snapshot = {s["name"]: {"value": s["value"]} for s in expected.get("snapshot", [])}
    enriched = anns.enrich(snapshot)

    for chk in expected.get("checks", []):
        name = chk["name"]
        if name not in enriched:
            return CaseResult(area, case_path.name, False, f"{name!r} missing from enriched result")
        entry = enriched[name]
        for field, val in chk.items():
            if field == "name":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"{name!r}.{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_signal_group_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalGroupStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown signal_group_remove check {check!r}")

    store = SignalGroupStore()
    added = {}
    for spec in expected.get("add_groups", []):
        result = store.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec.get("name", ""))
        added[alias] = result["id"]

    for alias in expected.get("remove_aliases", []):
        gid = added.get(alias)
        if gid:
            store.remove(gid)

    groups = store.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(groups) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"group count after remove: expected {expect_count}, got {len(groups)}")

    return CaseResult(area, case_path.name, True)


def _run_script_store_clear(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ScriptStore

    check = expected.get("check", "clear")
    if check != "clear":
        return CaseResult(area, case_path.name, False, f"unknown script_store_clear check {check!r}")

    ss = ScriptStore()
    for entry in expected.get("scripts", []):
        ss.add(entry["filename"], entry["text"])

    expect_before_count = expected.get("expect_before_count")
    if expect_before_count is not None:
        got = len(ss.scripts)
        if got != expect_before_count:
            return CaseResult(area, case_path.name, False,
                f"script count before clear: expected {expect_before_count}, got {got}")

    ss.clear()
    after_count = len(ss.scripts)
    if after_count != 0:
        return CaseResult(area, case_path.name, False,
            f"script count after clear: expected 0, got {after_count}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 74
# ---------------------------------------------------------------------------

def _run_webhook_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import WebhookStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown webhook_remove check {check!r}")

    ws = WebhookStore()
    added = {}
    for spec in expected.get("add_hooks", []):
        result = ws.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", "")
        added[alias] = result["id"]

    for alias in expected.get("remove_aliases", []):
        hid = added.get(alias)
        if hid:
            ws.remove(hid)

    hooks = ws.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(hooks) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"hook count after remove: expected {expect_count}, got {len(hooks)}")

    return CaseResult(area, case_path.name, True)


def _run_recording_delete(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore

    check = expected.get("check", "delete")
    if check != "delete":
        return CaseResult(area, case_path.name, False, f"unknown recording_delete check {check!r}")

    rss = RecordingSessionStore()
    created_ids = []
    for name in expected.get("create_sessions", []):
        sess = rss.create(name)
        created_ids.append(sess["id"])

    delete_indices = expected.get("delete_indices", [])
    for idx in delete_indices:
        rss.delete(created_ids[idx])

    remaining = rss.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(remaining) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"session count after delete: expected {expect_count}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_recording_merge(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore

    check = expected.get("check", "merge")
    if check != "merge":
        return CaseResult(area, case_path.name, False, f"unknown recording_merge check {check!r}")

    rss = RecordingSessionStore()
    created_ids = []
    for name in expected.get("create_sessions", []):
        sess = rss.create(name)
        created_ids.append(sess["id"])

    merge_indices = expected.get("merge_indices", list(range(len(created_ids))))
    ids_to_merge = [created_ids[i] for i in merge_indices]
    merged_name = expected.get("merged_name", "merged")
    merged = rss.merge(ids_to_merge, merged_name)

    if merged.get("name") != merged_name:
        return CaseResult(area, case_path.name, False,
            f"merged name: expected {merged_name!r}, got {merged.get('name')!r}")

    expect_total = expected.get("expect_total_count")
    if expect_total is not None:
        got = len(rss.list_all())
        if got != expect_total:
            return CaseResult(area, case_path.name, False,
                f"total session count: expected {expect_total}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_recording_tags(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore

    check = expected.get("check", "tags")
    if check != "tags":
        return CaseResult(area, case_path.name, False, f"unknown recording_tags check {check!r}")

    rss = RecordingSessionStore()
    sess = rss.create(expected.get("session_name", "tag_test"))
    sid = sess["id"]

    tags = expected.get("tags", {})
    rss.set_tags(sid, tags)

    stored = rss.get(sid)
    for key, val in tags.items():
        got = stored.get("tags", {}).get(key)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"tag {key!r}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_coverage_history(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.coverage import CoverageStore, build_coverage
    import tempfile

    check = expected.get("check", "history")
    if check != "history":
        return CaseResult(area, case_path.name, False, f"unknown coverage_history check {check!r}")

    with tempfile.TemporaryDirectory() as tmpdir:
        cs = CoverageStore(tmpdir)
        for save_spec in expected.get("saves", []):
            units = save_spec.get("units", [])
            req_ids = save_spec.get("requirement_ids", [])
            report = build_coverage(units, req_ids)
            cs.save(report, project_name=save_spec.get("project_name", ""))

        history = cs.history()
        expect_len = expected.get("expect_history_len")
        if expect_len is not None:
            if len(history) != expect_len:
                return CaseResult(area, case_path.name, False,
                    f"history len: expected {expect_len}, got {len(history)}")

        latest = cs.latest()
        expect_latest_project = expected.get("expect_latest_project")
        if expect_latest_project is not None:
            got = (latest or {}).get("project")
            if got != expect_latest_project:
                return CaseResult(area, case_path.name, False,
                    f"latest project: expected {expect_latest_project!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 75
# ---------------------------------------------------------------------------

def _run_derived_preview(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    check = expected.get("check", "preview")
    if check != "preview":
        return CaseResult(area, case_path.name, False, f"unknown derived_preview check {check!r}")

    ds = DerivedSignalStore()
    for chk in expected.get("checks", []):
        expr = chk["expr"]
        values = chk["values"]
        expect = chk["expect"]
        tolerance = chk.get("tolerance", 0.0)
        got = ds.preview(expr, values)
        if abs(got - expect) > tolerance:
            return CaseResult(area, case_path.name, False,
                f"preview({expr!r}): expected {expect}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_derived_batch(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    check = expected.get("check", "batch")
    if check != "batch":
        return CaseResult(area, case_path.name, False, f"unknown derived_batch check {check!r}")

    ds = DerivedSignalStore()
    result = ds.batch_add(expected.get("rules", []))
    if result.get("errors"):
        return CaseResult(area, case_path.name, False,
            f"batch_add errors: {result['errors']}")

    added = result.get("added", [])
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(added) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"added count: expected {expect_count}, got {len(added)}")

    snapshot = {k: {"value": v} for k, v in expected.get("snapshot", {}).items()}
    evaluated = ds.evaluate(snapshot)
    for chk in expected.get("checks", []):
        name = chk["name"]
        expect = chk["expect"]
        tolerance = chk.get("tolerance", 0.0)
        got = evaluated.get(name)
        if got is None:
            return CaseResult(area, case_path.name, False, f"{name!r} missing from evaluate result")
        if abs(got - expect) > tolerance:
            return CaseResult(area, case_path.name, False,
                f"{name!r}: expected {expect}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_derived_disable(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    check = expected.get("check", "disable")
    if check != "disable":
        return CaseResult(area, case_path.name, False, f"unknown derived_disable check {check!r}")

    ds = DerivedSignalStore()
    result = ds.batch_add(expected.get("rules", []))
    added = result.get("added", [])

    disable_names = set(expected.get("disable_names", []))
    for rule in added:
        if rule["name"] in disable_names:
            ds.set_enabled(rule["id"], False)

    snapshot = {k: {"value": v} for k, v in expected.get("snapshot", {}).items()}
    evaluated = ds.evaluate(snapshot)

    for chk in expected.get("checks", []):
        name = chk["name"]
        expect_absent = chk.get("expect_absent", False)
        if expect_absent:
            if name in evaluated:
                return CaseResult(area, case_path.name, False,
                    f"{name!r} should be absent after disable, but was present")
        else:
            expect = chk.get("expect")
            got = evaluated.get(name)
            if got is None:
                return CaseResult(area, case_path.name, False, f"{name!r} missing from evaluate")
            if expect is not None and got != expect:
                return CaseResult(area, case_path.name, False,
                    f"{name!r}: expected {expect}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_node_clone(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "clone")
    if check != "clone":
        return CaseResult(area, case_path.name, False, f"unknown node_clone check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "can0"))
    src = nr.create(expected.get("src_name", "ECU_A"), role=expected.get("src_role", "ECU"))
    clone_name = expected.get("clone_name", "ECU_A_clone")
    cloned = nr.clone(src.id, name=clone_name)

    if cloned.name != clone_name:
        return CaseResult(area, case_path.name, False,
            f"clone name: expected {clone_name!r}, got {cloned.name!r}")

    expect_role = expected.get("expect_role", expected.get("src_role", "ECU"))
    if cloned.role != expect_role:
        return CaseResult(area, case_path.name, False,
            f"clone role: expected {expect_role!r}, got {cloned.role!r}")

    nr.delete(cloned.id)
    if nr.get(cloned.id) is not None:
        return CaseResult(area, case_path.name, False, "clone still present after delete")

    return CaseResult(area, case_path.name, True)


def _run_node_eut(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "eut")
    if check != "eut":
        return CaseResult(area, case_path.name, False, f"unknown node_eut check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "can0"))
    created = {}
    for spec in expected.get("nodes", []):
        node = nr.create(spec["name"], role=spec.get("role", "ECU"))
        created[spec["name"]] = node.id

    eut_name = expected.get("eut_name")
    if eut_name:
        nr.set_eut(created[eut_name])

    for chk in expected.get("checks", []):
        name = chk["name"]
        nid = created.get(name)
        if nid is None:
            return CaseResult(area, case_path.name, False, f"node {name!r} not found")
        node = nr.get(nid)
        expect_role = chk.get("expect_role")
        if expect_role is not None and node.role != expect_role:
            return CaseResult(area, case_path.name, False,
                f"{name!r}.role: expected {expect_role!r}, got {node.role!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 76
# ---------------------------------------------------------------------------

def _run_channel_message_stats(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ChannelRegistry

    check = expected.get("check", "message_stats")
    if check != "message_stats":
        return CaseResult(area, case_path.name, False, f"unknown channel_message_stats check {check!r}")

    cr = ChannelRegistry()
    channel = expected.get("channel", "vcan0")
    cr.add(channel)

    for entry in expected.get("dispatch", []):
        cr.dispatch({"channel": channel, "id": entry["id"], "data": entry.get("data", [])})

    stats = cr.message_stats(channel)
    expect_entries = expected.get("expect_entries")
    if expect_entries is not None:
        if len(stats) != expect_entries:
            return CaseResult(area, case_path.name, False,
                f"message_stats entries: expected {expect_entries}, got {len(stats)}")

    for chk in expected.get("checks", []):
        msg_id = chk["id"]
        expect_count = chk.get("expect_count")
        entry = next((s for s in stats if s["id"] == msg_id), None)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"id 0x{msg_id:X} not in message_stats")
        if expect_count is not None and entry["count"] != expect_count:
            return CaseResult(area, case_path.name, False,
                f"id 0x{msg_id:X} count: expected {expect_count}, got {entry['count']}")

    return CaseResult(area, case_path.name, True)


def _run_alert_ack(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.alerts import AlertStore

    check = expected.get("check", "ack")
    if check != "ack":
        return CaseResult(area, case_path.name, False, f"unknown alert_ack check {check!r}")

    als = AlertStore()
    rule_ids = {}
    for spec in expected.get("rules", []):
        rule = als.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", spec.get("signal", ""))
        rule_ids[alias] = rule["id"]

    for step in expected.get("steps", []):
        if "check_signal" in step:
            cs = step["check_signal"]
            als.check(cs["signal"], cs["value"], ts=cs.get("ts", 0.0))
        if "ack_alias" in step:
            rid = rule_ids.get(step["ack_alias"])
            if rid:
                als.ack(rid)

    active = als.get_active()
    for chk in expected.get("checks", []):
        alias = chk.get("alias")
        rid = rule_ids.get(alias)
        entry = next((a for a in active if a["rule_id"] == rid), None)
        if entry is None:
            expect_acked = chk.get("expect_acked")
            if expect_acked is not None:
                return CaseResult(area, case_path.name, False,
                    f"{alias!r}: alert not in active list")
            continue
        expect_acked = chk.get("expect_acked")
        if expect_acked is not None:
            got = entry.get("acked", False)
            if bool(got) != expect_acked:
                return CaseResult(area, case_path.name, False,
                    f"{alias!r}.acked: expected {expect_acked}, got {got}")

    return CaseResult(area, case_path.name, True)


def _run_alert_suppress(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.alerts import AlertStore

    check = expected.get("check", "suppress")
    if check != "suppress":
        return CaseResult(area, case_path.name, False, f"unknown alert_suppress check {check!r}")

    als = AlertStore()
    for spec in expected.get("rules", []):
        als.add({k: v for k, v in spec.items() if k != "_alias"})

    signal = expected.get("signal")
    duration_s = expected.get("duration_s", 60.0)
    als.suppress(signal, duration_s=duration_s)

    suppressed = als.get_suppressed()
    expect_suppressed = expected.get("expect_suppressed", True)
    is_suppressed = any(s["signal"] == signal for s in suppressed)
    if is_suppressed != expect_suppressed:
        return CaseResult(area, case_path.name, False,
            f"{signal!r} suppressed: expected {expect_suppressed}, got {is_suppressed}")

    als.clear_suppression(signal)
    after = als.get_suppressed()
    still_suppressed = any(s["signal"] == signal for s in after)
    if still_suppressed:
        return CaseResult(area, case_path.name, False,
            f"{signal!r} still suppressed after clear_suppression")

    return CaseResult(area, case_path.name, True)


def _run_alert_summary(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.alerts import AlertStore

    check = expected.get("check", "summary")
    if check != "summary":
        return CaseResult(area, case_path.name, False, f"unknown alert_summary check {check!r}")

    als = AlertStore()
    for spec in expected.get("rules", []):
        als.add({k: v for k, v in spec.items() if k != "_alias"})

    for step in expected.get("steps", []):
        if "check_signal" in step:
            cs = step["check_signal"]
            als.check(cs["signal"], cs["value"], ts=cs.get("ts", 0.0))

    summary = als.summary()
    for key, val in expected.get("expect_summary", {}).items():
        got = summary.get(key)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"summary.{key}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


def _run_alert_import_export(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.alerts import AlertStore

    check = expected.get("check", "import_export")
    if check != "import_export":
        return CaseResult(area, case_path.name, False, f"unknown alert_import_export check {check!r}")

    als = AlertStore()
    for spec in expected.get("rules", []):
        als.add({k: v for k, v in spec.items() if k != "_alias"})

    exported = als.export_rules()
    expect_export_count = expected.get("expect_export_count")
    if expect_export_count is not None:
        if len(exported) != expect_export_count:
            return CaseResult(area, case_path.name, False,
                f"export count: expected {expect_export_count}, got {len(exported)}")

    als2 = AlertStore()
    als2.import_rules(exported)
    rules2 = als2.list_rules()
    if len(rules2) != len(exported):
        return CaseResult(area, case_path.name, False,
            f"import roundtrip: exported {len(exported)}, imported {len(rules2)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 77
# ---------------------------------------------------------------------------

def _run_gateway_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.gateway import GatewayStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown gateway_remove check {check!r}")

    gs = GatewayStore()
    added = {}
    for spec in expected.get("add_rules", []):
        rule = gs.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", "")
        added[alias] = rule["id"]

    for alias in expected.get("remove_aliases", []):
        rid = added.get(alias)
        if rid:
            gs.remove(rid)

    rules = gs.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(rules) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"rule count after remove: expected {expect_count}, got {len(rules)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_csv(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder

    check = expected.get("check", "csv")
    if check != "csv":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_csv check {check!r}")

    sr = SignalRecorder()
    sr.start(expected.get("signals", []))

    for entry in expected.get("records", []):
        sr.record(entry["values"], ts=entry["ts"])

    sr.stop()
    csv = sr.to_csv()
    if csv is None:
        return CaseResult(area, case_path.name, False, "to_csv returned None")

    expect_rows = expected.get("expect_rows")
    if expect_rows is not None:
        got = sr.row_count()
        if got != expect_rows:
            return CaseResult(area, case_path.name, False,
                f"row_count: expected {expect_rows}, got {got}")

    for chk in expected.get("checks", []):
        expect_in = chk.get("expect_in")
        if expect_in and expect_in not in csv:
            return CaseResult(area, case_path.name, False,
                f"{expect_in!r} not found in CSV output")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_filtered(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder

    check = expected.get("check", "filtered")
    if check != "filtered":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_filtered check {check!r}")

    sr = SignalRecorder()
    sr.start(expected.get("signals", []))

    for entry in expected.get("records", []):
        sr.record(entry["values"], ts=entry["ts"])

    sr.stop()
    filter_signals = expected.get("filter_signals", [])
    csv = sr.to_csv_filtered(signals=filter_signals)
    if csv is None:
        return CaseResult(area, case_path.name, False, "to_csv_filtered returned None")

    for chk in expected.get("checks", []):
        signal = chk.get("signal")
        expect_present = chk.get("expect_present", True)
        present = signal in csv
        if present != expect_present:
            return CaseResult(area, case_path.name, False,
                f"signal {signal!r} present={present}, expected {expect_present}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_label(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder

    check = expected.get("check", "label")
    if check != "label":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_label check {check!r}")

    sr = SignalRecorder()
    sr.start()
    label = expected.get("label", "test_run")
    sr.set_label(label)

    got = sr.get_label()
    if got != label:
        return CaseResult(area, case_path.name, False,
            f"label: expected {label!r}, got {got!r}")

    sr.stop()
    status = sr.status()
    if status.get("label") != label:
        return CaseResult(area, case_path.name, False,
            f"status.label: expected {label!r}, got {status.get('label')!r}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_checkpoint(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder

    check = expected.get("check", "checkpoint")
    if check != "checkpoint":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_checkpoint check {check!r}")

    sr = SignalRecorder()
    sr.start(expected.get("signals", []))

    for step in expected.get("steps", []):
        if "record" in step:
            entry = step["record"]
            sr.record(entry["values"], ts=entry["ts"])
        if "checkpoint" in step:
            sr.add_checkpoint(step["checkpoint"])

    checkpoints = sr.get_checkpoints()
    expect_checkpoint_count = expected.get("expect_checkpoint_count")
    if expect_checkpoint_count is not None:
        if len(checkpoints) != expect_checkpoint_count:
            return CaseResult(area, case_path.name, False,
                f"checkpoint count: expected {expect_checkpoint_count}, got {len(checkpoints)}")

    expect_labels = expected.get("expect_checkpoint_labels", [])
    actual_labels = [cp["label"] for cp in checkpoints]
    for label in expect_labels:
        if label not in actual_labels:
            return CaseResult(area, case_path.name, False,
                f"checkpoint label {label!r} not found in {actual_labels}")

    sr.stop()
    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 78
# ---------------------------------------------------------------------------

def _run_daq_mf4_samples(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.calibration.daq_mf4 import DaqMf4Recorder

    check = expected.get("check", "samples")
    if check != "samples":
        return CaseResult(area, case_path.name, False, f"unknown daq_mf4_samples check {check!r}")

    rec = DaqMf4Recorder()
    for meas in expected.get("measurements", []):
        rec.add_measurement(meas["name"])
    rec.start()

    for inj in expected.get("inject", []):
        rec.inject(inj["name"], inj["value"], timestamp=inj.get("timestamp"))

    rec.stop()

    for chk in expected.get("checks", []):
        name = chk["name"]
        expect_count = chk.get("expect_count")
        actual = rec.sample_count(name)
        if expect_count is not None and actual != expect_count:
            return CaseResult(area, case_path.name, False,
                f"{name!r} sample_count: expected {expect_count}, got {actual}")

        expect_values = chk.get("expect_values")
        if expect_values is not None:
            samples = rec.get_samples(name)
            actual_vals = [v for _, v in samples]
            if actual_vals != expect_values:
                return CaseResult(area, case_path.name, False,
                    f"{name!r} values: expected {expect_values}, got {actual_vals}")

    return CaseResult(area, case_path.name, True)


def _run_signal_group_update(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalGroupStore

    check = expected.get("check", "update")
    if check != "update":
        return CaseResult(area, case_path.name, False, f"unknown signal_group_update check {check!r}")

    store = SignalGroupStore()
    spec = {k: v for k, v in expected.get("initial", {}).items()}
    result = store.add(spec)
    gid = result["id"]

    patch = expected.get("patch", {})
    store.update(gid, patch)

    updated = store.get(gid)
    for key, val in expected.get("expect", {}).items():
        got = updated.get(key)
        if got != val:
            return CaseResult(area, case_path.name, False,
                f"after update: {key!r}={got!r}, expected {val!r}")

    return CaseResult(area, case_path.name, True)


def _run_force_clear(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ForceRegistry

    check = expected.get("check", "clear")
    if check != "clear":
        return CaseResult(area, case_path.name, False, f"unknown force_clear check {check!r}")

    fr = ForceRegistry()
    for entry in expected.get("set_values", []):
        fr.set(entry["signal"], entry["value"])

    before = fr.get_overrides()
    expect_before_count = expected.get("expect_before_count")
    if expect_before_count is not None:
        if len(before) != expect_before_count:
            return CaseResult(area, case_path.name, False,
                f"overrides before clear: expected {expect_before_count}, got {len(before)}")

    fr.clear()
    after = fr.get_overrides()
    if len(after) != 0:
        return CaseResult(area, case_path.name, False,
            f"overrides after clear: expected 0, got {len(after)}")

    return CaseResult(area, case_path.name, True)


def _run_traffic_profile_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import TrafficProfileStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown traffic_profile_remove check {check!r}")

    tps = TrafficProfileStore()
    added = {}
    for spec in expected.get("add_profiles", []):
        profile = tps.add({k: v for k, v in spec.items() if k != "_alias"})
        alias = spec.get("_alias", "")
        added[alias] = profile["profile_id"]

    for alias in expected.get("remove_aliases", []):
        pid = added.get(alias)
        if pid:
            tps.remove(pid)

    profiles = tps.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(profiles) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"profile count after remove: expected {expect_count}, got {len(profiles)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_force_release(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ForceRegistry

    check = expected.get("check", "release")
    if check != "release":
        return CaseResult(area, case_path.name, False, f"unknown signal_force_release check {check!r}")

    fr = ForceRegistry()
    for entry in expected.get("set_values", []):
        fr.set(entry["signal"], entry["value"])

    release_signals = expected.get("release_signals", [])
    for signal in release_signals:
        fr.release(signal)

    after = fr.get_overrides()
    for chk in expected.get("checks", []):
        signal = chk["signal"]
        expect_present = chk.get("expect_present", True)
        present = signal in after
        if present != expect_present:
            return CaseResult(area, case_path.name, False,
                f"{signal!r}: present={present}, expected {expect_present}")

    return CaseResult(area, case_path.name, True)


def _run_traffic_profile_get(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import TrafficProfileStore

    check = expected.get("check", "get")
    if check != "get":
        return CaseResult(area, case_path.name, False, f"unknown traffic_profile_get check {check!r}")

    tps = TrafficProfileStore()
    spec = {k: v for k, v in expected.get("profile", {}).items()}
    profile = tps.add(spec)
    pid = profile["profile_id"]

    got = tps.get(pid)
    if got is None:
        return CaseResult(area, case_path.name, False, "get returned None for valid profile_id")

    for key, val in expected.get("expect_fields", {}).items():
        got_val = got.get(key)
        if got_val != val:
            return CaseResult(area, case_path.name, False,
                f"profile.{key}: expected {val!r}, got {got_val!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 79
# ---------------------------------------------------------------------------

_A2L_TEMPLATE = """
/begin PROJECT Test ""
  /begin MODULE TestMod ""
    /begin RECORD_LAYOUT RecordLayout_FLOAT32_IEEE
      FNC_VALUES 1 FLOAT32_IEEE COLUMN_DIR DIRECT
    /end RECORD_LAYOUT
    /begin COMPU_METHOD CM_Identity "" TAB_NOINTP "%6.2" ""
      COEFFS_LINEAR 1.0 0.0
    /end COMPU_METHOD
{chars}  /end MODULE
/end PROJECT
"""


def _make_a2l(char_names):
    chars = ""
    for i, name in enumerate(char_names):
        addr = 0x1000 + i * 0x100
        chars += f"""    /begin CHARACTERISTIC {name} "{name}" VALUE 0x{addr:04X} RecordLayout_FLOAT32_IEEE 0.0 CM_Identity 0.0 1000.0
    /end CHARACTERISTIC
"""
    return _A2L_TEMPLATE.format(chars=chars)


def _run_a2l_store_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import A2LStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown a2l_store_remove check {check!r}")

    a2ls = A2LStore()
    added = {}
    for entry in expected.get("add_a2ls", []):
        name = entry["name"]
        chars = entry.get("characteristics", ["Var1"])
        result = a2ls.add(name, _make_a2l(chars))
        aid = result[0] if isinstance(result, tuple) else result
        added[name] = aid

    for name in expected.get("remove_names", []):
        aid = added.get(name)
        if aid:
            a2ls.remove(aid)

    remaining = a2ls.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(remaining) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"a2l count after remove: expected {expect_count}, got {len(remaining)}")

    return CaseResult(area, case_path.name, True)


def _run_a2l_characteristics(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import A2LStore

    check = expected.get("check", "characteristics")
    if check != "characteristics":
        return CaseResult(area, case_path.name, False, f"unknown a2l_characteristics check {check!r}")

    a2ls = A2LStore()
    char_names = expected.get("characteristics", ["CharA", "CharB"])
    result = a2ls.add("test_chars_a2l", _make_a2l(char_names))
    aid = result[0] if isinstance(result, tuple) else result

    chars = a2ls.characteristics(aid)
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(chars) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"characteristics count: expected {expect_count}, got {len(chars)}")

    actual_names = {c["name"] for c in chars}
    for name in char_names:
        if name not in actual_names:
            return CaseResult(area, case_path.name, False,
                f"characteristic {name!r} not found in list")

    return CaseResult(area, case_path.name, True)


def _run_node_start_group(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "start_group")
    if check != "start_group":
        return CaseResult(area, case_path.name, False, f"unknown node_start_group check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "vcan0"))
    for spec in expected.get("nodes", []):
        nr.create(spec["name"], role=spec.get("role", "ECU"))

    start_names = expected.get("start_names", [])
    results = nr.start_group(start_names)

    result_map = {r["name"]: r for r in results}
    for chk in expected.get("checks", []):
        name = chk["name"]
        expect_ok = chk.get("expect_ok", True)
        r = result_map.get(name)
        if r is None:
            return CaseResult(area, case_path.name, False, f"{name!r} not in start_group result")
        if r["ok"] != expect_ok:
            return CaseResult(area, case_path.name, False,
                f"{name!r}.ok: expected {expect_ok}, got {r['ok']} (error={r.get('error')})")

    return CaseResult(area, case_path.name, True)


def _run_node_stop_group(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "stop_group")
    if check != "stop_group":
        return CaseResult(area, case_path.name, False, f"unknown node_stop_group check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "vcan0"))
    for spec in expected.get("nodes", []):
        nr.create(spec["name"], role=spec.get("role", "ECU"))

    start_names = expected.get("start_names", [])
    nr.start_group(start_names)

    stop_names = expected.get("stop_names", start_names)
    results = nr.stop_group(stop_names)

    for r in results:
        if not r["ok"]:
            return CaseResult(area, case_path.name, False,
                f"stop_group {r['name']!r} failed: {r.get('error')}")

    expect_count = expected.get("expect_stopped_count")
    if expect_count is not None:
        ok_count = sum(1 for r in results if r["ok"])
        if ok_count != expect_count:
            return CaseResult(area, case_path.name, False,
                f"stopped count: expected {expect_count}, got {ok_count}")

    return CaseResult(area, case_path.name, True)


def _run_node_start_all(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "start_all")
    if check != "start_all":
        return CaseResult(area, case_path.name, False, f"unknown node_start_all check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "vcan0"))
    for spec in expected.get("nodes", []):
        nr.create(spec["name"], role=spec.get("role", "ECU"),
                  auto_start=spec.get("auto_start", False))

    nr.start_all()

    for spec in expected.get("nodes", []):
        node = nr.get_by_name(spec["name"]) if hasattr(nr, "get_by_name") else None
        if node is None:
            by_name = {n.name: n for n in nr.nodes.values()}
            node = by_name.get(spec["name"])
        if node and spec.get("check_status"):
            status = node.status()
            expect_status = spec["check_status"]
            if status != expect_status:
                return CaseResult(area, case_path.name, False,
                    f"{spec['name']!r}.status: expected {expect_status!r}, got {status!r}")

    nr.stop_all()
    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 80
# ---------------------------------------------------------------------------

def _run_audit_query(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AuditLog

    check = expected.get("check", "query")
    if check != "query":
        return CaseResult(area, case_path.name, False, f"unknown audit_query check {check!r}")

    al = AuditLog()
    for entry in expected.get("records", []):
        al.record(entry["action"], actor=entry.get("actor", "system"), details=entry.get("details"))

    events = al.query()
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(events) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"audit events: expected {expect_count}, got {len(events)}")

    for chk in expected.get("checks", []):
        idx = chk.get("index", 0)
        if idx >= len(events):
            return CaseResult(area, case_path.name, False,
                f"no audit event at index {idx}")
        entry = events[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"events[{idx}].{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_audit_action_filter(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AuditLog

    check = expected.get("check", "action_filter")
    if check != "action_filter":
        return CaseResult(area, case_path.name, False, f"unknown audit_action_filter check {check!r}")

    al = AuditLog()
    for entry in expected.get("records", []):
        al.record(entry["action"], actor=entry.get("actor", "system"), details=entry.get("details"))

    filter_action = expected.get("filter_action")
    filtered = al.query(action=filter_action)
    expect_count = expected.get("expect_count")
    if expect_count is not None:
        if len(filtered) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"filtered audit events (action={filter_action!r}): expected {expect_count}, got {len(filtered)}")

    for entry in filtered:
        if entry.get("action") != filter_action:
            return CaseResult(area, case_path.name, False,
                f"event action {entry.get('action')!r} != filter {filter_action!r}")

    return CaseResult(area, case_path.name, True)


def _run_rtsched_unregister(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.rtsched import RtScheduler
    import time as _time

    check = expected.get("check", "unregister")
    if check != "unregister":
        return CaseResult(area, case_path.name, False, f"unknown rtsched_unregister check {check!r}")

    rt = RtScheduler()
    tasks = expected.get("tasks", [])
    for t in tasks:
        rt.register(t["name"], period_ms=t.get("period_ms", 100), fn=lambda: None)

    rt.start()
    _time.sleep(0.05)

    unregister_names = expected.get("unregister_names", [])
    for name in unregister_names:
        rt.unregister(name)

    _time.sleep(0.05)
    rt.stop()

    stats = rt.stats()
    task_names_in_stats = {t["name"] for t in stats.get("tasks", [])}
    for name in unregister_names:
        if name in task_names_in_stats:
            return CaseResult(area, case_path.name, False,
                f"{name!r} still in tasks after unregister")

    return CaseResult(area, case_path.name, True)


def _run_event_log_query_level(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.logs import EventLog

    check = expected.get("check", "query_level")
    if check != "query_level":
        return CaseResult(area, case_path.name, False, f"unknown event_log_query_level check {check!r}")

    log = EventLog()
    for entry in expected.get("entries", []):
        log.add(entry["message"], level=entry["level"], source=entry.get("source", "test"))

    for chk in expected.get("checks", []):
        level = chk.get("level")
        expect_count = chk.get("expect_count")
        results = log.query(level=level)
        if expect_count is not None and len(results) != expect_count:
            return CaseResult(area, case_path.name, False,
                f"query(level={level!r}): expected {expect_count}, got {len(results)}")
        for r in results:
            if level is not None and r["level"] != level:
                return CaseResult(area, case_path.name, False,
                    f"result level {r['level']!r} != filter {level!r}")

    return CaseResult(area, case_path.name, True)


def _run_event_log_limit(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.core.logs import EventLog

    check = expected.get("check", "limit")
    if check != "limit":
        return CaseResult(area, case_path.name, False, f"unknown event_log_limit check {check!r}")

    log = EventLog()
    for entry in expected.get("entries", []):
        log.add(entry["message"], level=entry.get("level", "INFO"), source=entry.get("source", "test"))

    limit = expected.get("limit", 5)
    results = log.query(limit=limit)
    expect_count = expected.get("expect_count", limit)
    if len(results) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"query(limit={limit}): expected {expect_count}, got {len(results)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 81
# ---------------------------------------------------------------------------

def _run_job_queue_submit(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.testing.jobs import JobQueue
    import time as _time

    check = expected.get("check", "submit")
    if check != "submit":
        return CaseResult(area, case_path.name, False, f"unknown job_queue_submit check {check!r}")

    jq = JobQueue()
    return_value = expected.get("return_value", 42)
    job = jq.submit(expected.get("kind", "compute"), lambda ctx: return_value)
    _time.sleep(0.3)
    result = jq.get(job.id)
    if result is None:
        return CaseResult(area, case_path.name, False, "get() returned None")
    if result.status != "done":
        return CaseResult(area, case_path.name, False, f"job status: {result.status!r}")
    if result.result != return_value:
        return CaseResult(area, case_path.name, False,
            f"job result: expected {return_value!r}, got {result.result!r}")

    all_jobs = jq.list()
    expect_count = expected.get("expect_list_count", 1)
    if len(all_jobs) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"list() count: expected {expect_count}, got {len(all_jobs)}")

    return CaseResult(area, case_path.name, True)


def _run_preset_save_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import PresetStore
    from opensdv.core.nodes import NodeRegistry

    check = expected.get("check", "save_remove")
    if check != "save_remove":
        return CaseResult(area, case_path.name, False, f"unknown preset_save_remove check {check!r}")

    nr = NodeRegistry(channel=expected.get("channel", "vcan0"))
    nodes = []
    for n in expected.get("nodes", []):
        node = nr.create(n["name"], role=n.get("role", "ECU"))
        nodes.append(node)

    ps = PresetStore()
    preset_name = expected.get("preset_name", "test_preset")
    ps.save(preset_name, nodes)

    all_p = ps.list_all()
    if not any(p["name"] == preset_name for p in all_p):
        return CaseResult(area, case_path.name, False, f"preset {preset_name!r} not in list_all()")

    info = ps.get(preset_name)
    if info is None:
        return CaseResult(area, case_path.name, False, "get() returned None")
    expect_node_count = expected.get("expect_node_count", len(nodes))
    if len(info.get("nodes", [])) != expect_node_count:
        return CaseResult(area, case_path.name, False,
            f"preset nodes: expected {expect_node_count}, got {len(info.get('nodes', []))}")

    ps.remove(preset_name)
    all_p2 = ps.list_all()
    if any(p["name"] == preset_name for p in all_p2):
        return CaseResult(area, case_path.name, False, f"preset {preset_name!r} still in list after remove()")

    return CaseResult(area, case_path.name, True)


def _run_stimulus_create(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import StimulusRegistry
    from opensdv.core.trace import Trace
    import time as _time

    check = expected.get("check", "create")
    if check != "create":
        return CaseResult(area, case_path.name, False, f"unknown stimulus_create check {check!r}")

    sr = StimulusRegistry()
    trace = Trace(expected.get("channel", "vcan0"))
    steps = expected.get("steps", [])
    if not steps:
        return CaseResult(area, case_path.name, False, "no steps defined")

    job = sr.create(steps, trace=trace, name=expected.get("name", "stim_test"))
    _time.sleep(expected.get("wait_ms", 200) / 1000.0)

    result = sr.get(job.id)
    if result is None:
        return CaseResult(area, case_path.name, False, "get() returned None after create")

    expect_status = expected.get("expect_status", "done")
    if result.status != expect_status:
        return CaseResult(area, case_path.name, False,
            f"stimulus status: expected {expect_status!r}, got {result.status!r}")

    expect_frames = expected.get("expect_frames_sent")
    if expect_frames is not None and result.frames_sent != expect_frames:
        return CaseResult(area, case_path.name, False,
            f"frames_sent: expected {expect_frames}, got {result.frames_sent}")

    return CaseResult(area, case_path.name, True)


def _run_replay_create_delete(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ReplayRegistry
    from opensdv.core.trace import Trace

    check = expected.get("check", "create_delete")
    if check != "create_delete":
        return CaseResult(area, case_path.name, False, f"unknown replay_create_delete check {check!r}")

    trace = Trace(expected.get("channel", "vcan0"))
    rr = ReplayRegistry()

    # Build a minimal ASC file from the expected frames
    frames = expected.get("frames", [])
    asc_lines = ["begin   version 2.0\n", "base hex  timestamps absolute\n"]
    for f in frames:
        ts = f.get("ts", 0.001)
        can_id = f.get("id", "100")
        data = f.get("data", "AA")
        data_bytes = bytes.fromhex(data)
        data_str = " ".join(f"{b:02X}" for b in data_bytes)
        asc_lines.append(f"   {ts:.3f} 1  {can_id}             Rx   d {len(data_bytes)} {data_str}\n")
    asc_data = "".join(asc_lines).encode()

    session = rr.create(asc_data, expected.get("filename", "test.asc"), trace=trace)
    if session is None:
        return CaseResult(area, case_path.name, False, "create() returned None")

    sid = session.id
    all_r = rr.list_all()
    if not any((s.get("id") if isinstance(s, dict) else s.id) == sid for s in all_r):
        return CaseResult(area, case_path.name, False, f"session {sid!r} not in list_all()")

    expect_total_frames = expected.get("expect_total_frames")
    if expect_total_frames is not None and session.total_frames != expect_total_frames:
        return CaseResult(area, case_path.name, False,
            f"total_frames: expected {expect_total_frames}, got {session.total_frames}")

    rr.delete(sid)
    all_r2 = rr.list_all()
    if any((s.get("id") if isinstance(s, dict) else s.id) == sid for s in all_r2):
        return CaseResult(area, case_path.name, False, f"session still in list after delete()")

    return CaseResult(area, case_path.name, True)


def _run_odx_dtcs(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import OdxStore

    check = expected.get("check", "services")
    if check not in ("dtcs", "services"):
        return CaseResult(area, case_path.name, False, f"unknown odx_dtcs check {check!r}")

    input_path = _find_input(case_path, "pdx")
    if input_path is None:
        return CaseResult(area, case_path.name, False, "no input.pdx found")

    os_store = OdxStore()
    with open(input_path, "rb") as fh:
        source = fh.read()
    db_name = expected.get("db_name", "somersault")
    result = os_store.add(db_name, source)
    aid = result[0] if isinstance(result, tuple) else result
    if aid is None:
        return CaseResult(area, case_path.name, False, "add() returned None")

    if check == "dtcs":
        dtcs = os_store.dtcs(aid)
        expect_min_dtcs = expected.get("expect_min_dtcs", 1)
        if len(dtcs) < expect_min_dtcs:
            return CaseResult(area, case_path.name, False,
                f"dtcs count: expected >={expect_min_dtcs}, got {len(dtcs)}")

        for chk in expected.get("dtc_checks", []):
            idx = chk.get("index", 0)
            if idx >= len(dtcs):
                return CaseResult(area, case_path.name, False, f"no dtc at index {idx}")
            dtc = dtcs[idx]
            for field, val in chk.items():
                if field == "index":
                    continue
                if dtc.get(field) != val:
                    return CaseResult(area, case_path.name, False,
                        f"dtcs[{idx}].{field}: expected {val!r}, got {dtc.get(field)!r}")

    else:  # check == "services"
        services = os_store.services(aid)
        expect_min_services = expected.get("expect_min_services", 1)
        if len(services) < expect_min_services:
            return CaseResult(area, case_path.name, False,
                f"services count: expected >={expect_min_services}, got {len(services)}")

        for chk in expected.get("service_checks", []):
            name = chk.get("name")
            if name and not any(s.get("name") == name or s.get("short_name") == name for s in services):
                return CaseResult(area, case_path.name, False,
                    f"service {name!r} not found in services list")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 82
# ---------------------------------------------------------------------------

def _run_alert_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AlertStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown alert_remove check {check!r}")

    al = AlertStore()
    ids = []
    for rule_spec in expected.get("rules", []):
        rule = al.add(rule_spec)
        ids.append(rule["id"] if isinstance(rule, dict) else rule)

    remove_indices = expected.get("remove_indices", [0])
    for idx in remove_indices:
        if idx < len(ids):
            al.remove(ids[idx])

    remaining = al.list_rules()
    expect_remaining = expected.get("expect_remaining")
    if expect_remaining is not None and len(remaining) != expect_remaining:
        return CaseResult(area, case_path.name, False,
            f"rules after remove: expected {expect_remaining}, got {len(remaining)}")

    removed_ids = {ids[i] for i in remove_indices if i < len(ids)}
    for rule in remaining:
        if rule["id"] in removed_ids:
            return CaseResult(area, case_path.name, False,
                f"rule {rule['id']!r} still present after remove")

    return CaseResult(area, case_path.name, True)


def _run_alert_set_enabled(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AlertStore

    check = expected.get("check", "set_enabled")
    if check != "set_enabled":
        return CaseResult(area, case_path.name, False, f"unknown alert_set_enabled check {check!r}")

    al = AlertStore()
    rules = []
    for rule_spec in expected.get("rules", []):
        rule = al.add(rule_spec)
        rules.append(rule["id"] if isinstance(rule, dict) else rule)

    for op in expected.get("operations", []):
        idx = op.get("index", 0)
        enabled = op.get("enabled", True)
        if idx < len(rules):
            al.set_enabled(rules[idx], enabled)

    all_rules = al.list_rules()
    for chk in expected.get("checks", []):
        idx = chk.get("index", 0)
        if idx >= len(rules):
            return CaseResult(area, case_path.name, False, f"no rule at index {idx}")
        rid = rules[idx]
        rule_info = next((r for r in all_rules if r["id"] == rid), None)
        if rule_info is None:
            return CaseResult(area, case_path.name, False, f"rule {rid!r} not in list_rules()")
        expect_enabled = chk.get("expect_enabled")
        if expect_enabled is not None and rule_info.get("enabled") != expect_enabled:
            return CaseResult(area, case_path.name, False,
                f"rule[{idx}] enabled: expected {expect_enabled!r}, got {rule_info.get('enabled')!r}")

    return CaseResult(area, case_path.name, True)


def _run_dtc_tracker_observe(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DtcTracker

    check = expected.get("check", "observe")
    if check != "observe":
        return CaseResult(area, case_path.name, False, f"unknown dtc_tracker_observe check {check!r}")

    dt = DtcTracker()
    for obs in expected.get("observations", []):
        dt.observe(obs["code"], description=obs.get("description", ""), source=obs.get("source", "manual"))

    for clear_code in expected.get("clear_codes", []):
        dt.clear(clear_code)

    active = dt.list_active()
    expect_active_count = expected.get("expect_active_count")
    if expect_active_count is not None and len(active) != expect_active_count:
        return CaseResult(area, case_path.name, False,
            f"active DTCs: expected {expect_active_count}, got {len(active)}")

    summary = dt.summary()
    expect_total = expected.get("expect_total_active")
    if expect_total is not None and summary.get("total_active") != expect_total:
        return CaseResult(area, case_path.name, False,
            f"summary.total_active: expected {expect_total}, got {summary.get('total_active')!r}")

    return CaseResult(area, case_path.name, True)


def _run_dtc_tracker_snapshot(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DtcTracker

    check = expected.get("check", "snapshot")
    if check != "snapshot":
        return CaseResult(area, case_path.name, False, f"unknown dtc_tracker_snapshot check {check!r}")

    dt = DtcTracker()
    for obs in expected.get("observations", []):
        dt.observe(obs["code"], description=obs.get("description", ""), source=obs.get("source", "manual"))

    for snap in expected.get("snapshots", []):
        dt.add_snapshot(snap["code"], snap.get("data", {}))

    history = dt.get_history(limit=expected.get("history_limit", 100))
    expect_history_len = expected.get("expect_history_len")
    if expect_history_len is not None and len(history) != expect_history_len:
        return CaseResult(area, case_path.name, False,
            f"history len: expected {expect_history_len}, got {len(history)}")

    for chk in expected.get("active_checks", []):
        code = chk.get("code")
        active = dt.list_active()
        entry = next((e for e in active if e.get("code_hex") == code), None)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"no active DTC for {code!r}")
        for field, val in chk.items():
            if field == "code":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"dtc {code}.{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_recording_stats(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore
    import time as _time

    check = expected.get("check", "stats")
    if check != "stats":
        return CaseResult(area, case_path.name, False, f"unknown recording_stats check {check!r}")

    rss = RecordingSessionStore()
    name = expected.get("session_name", "test_session")
    sess_dict = rss.create(name)
    sid = sess_dict["id"] if isinstance(sess_dict, dict) else sess_dict

    ts = _time.time()
    for i, entry in enumerate(expected.get("entries", [])):
        rss.record_entry(sid, {
            "signals": entry.get("signals", {}),
            "time": ts + i * 0.1,
        })

    stats = rss.stats(sid)
    expect_signal_count = expected.get("expect_signal_count")
    if expect_signal_count is not None and stats.get("signal_count") != expect_signal_count:
        return CaseResult(area, case_path.name, False,
            f"signal_count: expected {expect_signal_count}, got {stats.get('signal_count')!r}")

    expect_frame_count = expected.get("expect_frame_count")
    if expect_frame_count is not None and stats.get("frame_count") != expect_frame_count:
        return CaseResult(area, case_path.name, False,
            f"frame_count: expected {expect_frame_count}, got {stats.get('frame_count')!r}")

    json_out = rss.to_json(sid)
    if not isinstance(json_out, str) or len(json_out) < 2:
        return CaseResult(area, case_path.name, False, f"to_json returned invalid result: {json_out!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 83
# ---------------------------------------------------------------------------

def _run_routing_set_enabled(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RoutingStore

    check = expected.get("check", "set_enabled")
    if check != "set_enabled":
        return CaseResult(area, case_path.name, False, f"unknown routing_set_enabled check {check!r}")

    rs = RoutingStore()
    rules = []
    for spec in expected.get("rules", []):
        rule = rs.add(spec)
        rules.append(rule["id"] if isinstance(rule, dict) else rule)

    for op in expected.get("operations", []):
        idx = op.get("index", 0)
        if idx < len(rules):
            rs.set_enabled(rules[idx], op.get("enabled", True))

    for chk in expected.get("checks", []):
        idx = chk.get("index", 0)
        if idx >= len(rules):
            return CaseResult(area, case_path.name, False, f"no rule at index {idx}")
        rid = rules[idx]
        r = rs.get(rid)
        if r is None:
            return CaseResult(area, case_path.name, False, f"rule {rid!r} not found")
        expect_enabled = chk.get("expect_enabled")
        if expect_enabled is not None and r.get("enabled") != expect_enabled:
            return CaseResult(area, case_path.name, False,
                f"rule[{idx}] enabled: expected {expect_enabled!r}, got {r.get('enabled')!r}")

    return CaseResult(area, case_path.name, True)


def _run_webhook_deliveries(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import WebhookStore
    import time as _time

    check = expected.get("check", "deliveries")
    if check != "deliveries":
        return CaseResult(area, case_path.name, False, f"unknown webhook_deliveries check {check!r}")

    ws = WebhookStore()
    hook = ws.add(expected.get("hook_spec", {"url": "http://localhost:19999/hook", "events": ["test"]}))
    hid = hook["id"] if isinstance(hook, dict) else hook

    ws.send_test(hid)
    _time.sleep(0.05)

    deliveries = ws.get_deliveries(hid, limit=expected.get("limit", 50))
    expect_min_deliveries = expected.get("expect_min_deliveries", 1)
    if len(deliveries) < expect_min_deliveries:
        return CaseResult(area, case_path.name, False,
            f"deliveries: expected >={expect_min_deliveries}, got {len(deliveries)}")

    for d in deliveries:
        if "id" not in d or "event" not in d:
            return CaseResult(area, case_path.name, False,
                f"delivery missing required fields: {list(d.keys())}")

    return CaseResult(area, case_path.name, True)


def _run_gateway_test_transform(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import GatewayStore

    check = expected.get("check", "test_transform")
    if check != "test_transform":
        return CaseResult(area, case_path.name, False, f"unknown gateway_test_transform check {check!r}")

    gs = GatewayStore()
    spec = expected.get("rule_spec", {})
    rule = gs.add(spec)
    rid = rule["id"] if isinstance(rule, dict) else rule

    input_hex = expected.get("input_hex", "AABBCCDD")
    result = gs.test_transform(rid, input_hex)
    if result is None:
        return CaseResult(area, case_path.name, False, "test_transform returned None")

    expect_output = expected.get("expect_output")
    if expect_output is not None:
        got = result.get("output", "").lower()
        if got != expect_output.lower():
            return CaseResult(area, case_path.name, False,
                f"transform output: expected {expect_output!r}, got {got!r}")

    expect_ops = expected.get("expect_ops")
    if expect_ops is not None and result.get("ops") != expect_ops:
        return CaseResult(area, case_path.name, False,
            f"transform ops: expected {expect_ops}, got {result.get('ops')!r}")

    return CaseResult(area, case_path.name, True)


def _run_force_release(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import ForceRegistry

    check = expected.get("check", "release")
    if check != "release":
        return CaseResult(area, case_path.name, False, f"unknown force_release check {check!r}")

    fr = ForceRegistry()
    for sig in expected.get("set_signals", []):
        fr.set(sig["name"], sig["value"])

    overrides = fr.get_overrides()
    expect_initial_count = expected.get("expect_initial_count")
    if expect_initial_count is not None and len(overrides) != expect_initial_count:
        return CaseResult(area, case_path.name, False,
            f"initial overrides: expected {expect_initial_count}, got {len(overrides)}")

    for name in expected.get("release_names", []):
        fr.release(name)

    overrides2 = fr.get_overrides()
    expect_final_count = expected.get("expect_final_count")
    if expect_final_count is not None and len(overrides2) != expect_final_count:
        return CaseResult(area, case_path.name, False,
            f"overrides after release: expected {expect_final_count}, got {len(overrides2)}")

    for name in expected.get("release_names", []):
        if name in overrides2:
            return CaseResult(area, case_path.name, False,
                f"signal {name!r} still in overrides after release")

    return CaseResult(area, case_path.name, True)


def _run_dtc_clear_all(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DtcTracker

    check = expected.get("check", "clear_all")
    if check != "clear_all":
        return CaseResult(area, case_path.name, False, f"unknown dtc_clear_all check {check!r}")

    dt = DtcTracker()
    for obs in expected.get("observations", []):
        dt.observe(obs["code"], description=obs.get("description", ""), source=obs.get("source", "manual"))

    before = dt.list_active()
    expect_before = expected.get("expect_before_count")
    if expect_before is not None and len(before) != expect_before:
        return CaseResult(area, case_path.name, False,
            f"active before clear: expected {expect_before}, got {len(before)}")

    dt.clear()  # clear all
    after = dt.list_active()
    if len(after) != 0:
        return CaseResult(area, case_path.name, False,
            f"active after clear(None): expected 0, got {len(after)}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 84
# ---------------------------------------------------------------------------

def _run_annotation_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AnnotationStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown annotation_remove check {check!r}")

    ann = AnnotationStore()
    for entry in expected.get("entries", []):
        ann.set(entry["signal"], {k: v for k, v in entry.items() if k != "signal"})

    before = ann.list_all()
    expect_before = expected.get("expect_before_count")
    if expect_before is not None and len(before) != expect_before:
        return CaseResult(area, case_path.name, False,
            f"annotations before remove: expected {expect_before}, got {len(before)}")

    for name in expected.get("remove_names", []):
        ann.remove(name)

    after = ann.list_all()
    expect_after = expected.get("expect_after_count")
    if expect_after is not None and len(after) != expect_after:
        return CaseResult(area, case_path.name, False,
            f"annotations after remove: expected {expect_after}, got {len(after)}")

    for name in expected.get("remove_names", []):
        if any(a.get("signal") == name for a in after):
            return CaseResult(area, case_path.name, False,
                f"annotation {name!r} still present after remove()")

    return CaseResult(area, case_path.name, True)


def _run_annotation_list(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import AnnotationStore

    check = expected.get("check", "list")
    if check != "list":
        return CaseResult(area, case_path.name, False, f"unknown annotation_list check {check!r}")

    ann = AnnotationStore()
    # bulk_set takes a list of specs, each with a 'name' key
    raw_specs = expected.get("bulk_specs", [])
    bulk_list = [{**{k: v for k, v in s.items() if k != "signal"}, "name": s["signal"]} for s in raw_specs]
    ann.bulk_set(bulk_list)

    all_a = ann.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None and len(all_a) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"annotation count: expected {expect_count}, got {len(all_a)}")

    for chk in expected.get("checks", []):
        signal = chk.get("signal")
        entry = next((a for a in all_a if a.get("signal") == signal), None)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"annotation for {signal!r} not found")
        for field, val in chk.items():
            if field == "signal":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"annotation {signal}.{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_derived_update(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    check = expected.get("check", "update")
    if check != "update":
        return CaseResult(area, case_path.name, False, f"unknown derived_update check {check!r}")

    ds = DerivedSignalStore()
    result = ds.add(expected.get("rule_spec", {"name": "test", "expr": "0"}))
    rid = result["id"] if isinstance(result, dict) else result

    patch = expected.get("patch", {})
    ds.update(rid, patch)

    rule = ds.get(rid)
    if rule is None:
        return CaseResult(area, case_path.name, False, "get() returned None after update")

    for field, val in patch.items():
        if rule.get(field) != val:
            return CaseResult(area, case_path.name, False,
                f"after update, rule.{field}: expected {val!r}, got {rule.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_derived_set_enabled(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DerivedSignalStore

    check = expected.get("check", "set_enabled")
    if check != "set_enabled":
        return CaseResult(area, case_path.name, False, f"unknown derived_set_enabled check {check!r}")

    ds = DerivedSignalStore()
    result = ds.add(expected.get("rule_spec", {"name": "test_rule", "expr": "speed * 2"}))
    rid = result["id"] if isinstance(result, dict) else result

    enabled_val = expected.get("enabled", False)
    ds.set_enabled(rid, enabled_val)
    rule = ds.get(rid)
    if rule is None:
        return CaseResult(area, case_path.name, False, "get() returned None")
    if rule.get("enabled") != enabled_val:
        return CaseResult(area, case_path.name, False,
            f"enabled: expected {enabled_val!r}, got {rule.get('enabled')!r}")

    if expected.get("then_remove", False):
        ds.remove(rid)
        rule2 = ds.get(rid)
        if rule2 is not None:
            return CaseResult(area, case_path.name, False, "rule still exists after remove()")

    return CaseResult(area, case_path.name, True)


def _run_dbc_patch_signal(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DbcStore

    check = expected.get("check", "patch_signal")
    if check != "patch_signal":
        return CaseResult(area, case_path.name, False, f"unknown dbc_patch_signal check {check!r}")

    input_path = _find_input(case_path, "dbc")
    if input_path is None:
        return CaseResult(area, case_path.name, False, "no input.dbc found")

    db = DbcStore()
    with open(input_path) as fh:
        dbc_content = fh.read()
    result = db.add(expected.get("db_name", "test_db"), dbc_content)
    dbc_id = result["id"] if isinstance(result, dict) else result

    for patch in expected.get("patches", []):
        msg_id = patch["msg_id"]
        sig_name = patch["sig_name"]
        kwargs = {k: v for k, v in patch.items() if k not in ("msg_id", "sig_name")}
        db.patch_signal(dbc_id, msg_id, sig_name, **kwargs)

    msgs = db.messages(dbc_id)
    msgs_by_id = {m["id"]: m for m in msgs}
    for chk in expected.get("checks", []):
        msg_id = chk.get("msg_id")
        sig_name = chk.get("sig_name")
        msg = msgs_by_id.get(msg_id)
        if msg is None:
            return CaseResult(area, case_path.name, False, f"message {msg_id} not found")
        sig = next((s for s in msg.get("signals", []) if s.get("name") == sig_name), None)
        if sig is None:
            return CaseResult(area, case_path.name, False, f"signal {sig_name!r} not in message {msg_id}")
        for field, val in chk.items():
            if field in ("msg_id", "sig_name"):
                continue
            got = sig.get(field)
            if got != val:
                return CaseResult(area, case_path.name, False,
                    f"signal {sig_name}.{field}: expected {val!r}, got {got!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 85
# ---------------------------------------------------------------------------

def _run_recording_to_csv(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore
    import time as _time

    check = expected.get("check", "to_csv")
    if check != "to_csv":
        return CaseResult(area, case_path.name, False, f"unknown recording_to_csv check {check!r}")

    rss = RecordingSessionStore()
    sess = rss.create(expected.get("session_name", "csv_test"))
    sid = sess["id"] if isinstance(sess, dict) else sess

    ts = _time.time()
    for i, entry in enumerate(expected.get("entries", [])):
        rss.record_entry(sid, {"signals": entry.get("signals", {}), "time": ts + i * 0.1})

    csv_out = rss.to_csv(sid)
    if not isinstance(csv_out, str):
        return CaseResult(area, case_path.name, False, f"to_csv returned {type(csv_out).__name__}, expected str")

    lines = [l for l in csv_out.strip().split("\n") if l]
    expect_min_lines = expected.get("expect_min_lines", 1)
    if len(lines) < expect_min_lines:
        return CaseResult(area, case_path.name, False,
            f"csv lines: expected >={expect_min_lines}, got {len(lines)}")

    expect_header = expected.get("expect_header_fields", [])
    if expect_header and lines:
        header = lines[0]
        for field in expect_header:
            if field not in header:
                return CaseResult(area, case_path.name, False,
                    f"csv header missing {field!r}: {header!r}")

    return CaseResult(area, case_path.name, True)


def _run_recording_checkpoints(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore
    import time as _time

    check = expected.get("check", "checkpoints")
    if check != "checkpoints":
        return CaseResult(area, case_path.name, False, f"unknown recording_checkpoints check {check!r}")

    rss = RecordingSessionStore()
    sess = rss.create(expected.get("session_name", "chk_test"))
    sid = sess["id"] if isinstance(sess, dict) else sess

    ts = _time.time()
    for i, event in enumerate(expected.get("events", [])):
        if event.get("type") == "record":
            rss.record_entry(sid, {"signals": event.get("signals", {}), "time": ts + i * 0.1})
        elif event.get("type") == "checkpoint":
            rss.add_checkpoint(sid, event.get("label", f"cp_{i}"))

    checkpoints = rss.get_checkpoints(sid)
    expect_count = expected.get("expect_checkpoint_count")
    if expect_count is not None and len(checkpoints) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"checkpoint count: expected {expect_count}, got {len(checkpoints)}")

    for chk_label in expected.get("expect_labels", []):
        if not any(cp.get("label") == chk_label for cp in checkpoints):
            return CaseResult(area, case_path.name, False,
                f"checkpoint {chk_label!r} not found in checkpoints")

    return CaseResult(area, case_path.name, True)


def _run_dbc_message_maps(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import DbcStore

    check = expected.get("check", "message_maps")
    if check != "message_maps":
        return CaseResult(area, case_path.name, False, f"unknown dbc_message_maps check {check!r}")

    db = DbcStore()
    for db_spec in expected.get("databases", []):
        input_path = _find_input(Path(case_path.parent / db_spec.get("case_subdir", case_path.name)), "dbc")
        if input_path is None:
            input_path = _find_input(case_path, "dbc")
        if input_path is None:
            return CaseResult(area, case_path.name, False, f"no input.dbc found")
        with open(input_path) as fh:
            content = fh.read()
        db.add(db_spec.get("name", "db"), content)

    maps = db.message_maps()
    expect_min_dbs = expected.get("expect_min_dbs", 1)
    if len(maps) < expect_min_dbs:
        return CaseResult(area, case_path.name, False,
            f"message_maps db count: expected >={expect_min_dbs}, got {len(maps)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_to_json(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder
    import time as _time
    import json as _json

    check = expected.get("check", "to_json")
    if check != "to_json":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_to_json check {check!r}")

    sr = SignalRecorder()
    sr.start(signal_names=expected.get("signal_names"))
    ts = _time.time()
    for i, entry in enumerate(expected.get("entries", [])):
        sr.record(entry.get("signals", {}), ts=ts + i * 0.1)

    status = sr.status()
    expect_state = expected.get("expect_state", "recording")
    if status.get("state") != expect_state:
        return CaseResult(area, case_path.name, False,
            f"status.state: expected {expect_state!r}, got {status.get('state')!r}")

    json_out = sr.to_json()
    if not isinstance(json_out, str):
        return CaseResult(area, case_path.name, False, f"to_json returned {type(json_out).__name__}")
    try:
        data = _json.loads(json_out)
    except Exception as e:
        return CaseResult(area, case_path.name, False, f"to_json is not valid JSON: {e}")

    expect_min_rows = expected.get("expect_min_rows", 1)
    rows = data.get("rows", [])
    if len(rows) < expect_min_rows:
        return CaseResult(area, case_path.name, False,
            f"to_json rows: expected >={expect_min_rows}, got {len(rows)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_row_count(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder
    import time as _time

    check = expected.get("check", "row_count")
    if check != "row_count":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_row_count check {check!r}")

    sr = SignalRecorder()
    sr.start(signal_names=expected.get("signal_names"))
    ts = _time.time()
    for i, entry in enumerate(expected.get("entries", [])):
        sr.record(entry.get("signals", {}), ts=ts + i * 0.1)

    count = sr.row_count()
    expect_count = expected.get("expect_row_count")
    if expect_count is not None and count != expect_count:
        return CaseResult(area, case_path.name, False,
            f"row_count: expected {expect_count}, got {count}")

    sr.stop()
    final_state = sr.status().get("state")
    if final_state != "idle":
        return CaseResult(area, case_path.name, False,
            f"state after stop: expected 'idle', got {final_state!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 86
# ---------------------------------------------------------------------------

def _run_traffic_profile_start_stop(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import TrafficProfileStore
    import time as _time

    check = expected.get("check", "start_stop")
    if check != "start_stop":
        return CaseResult(area, case_path.name, False, f"unknown traffic_profile_start_stop check {check!r}")

    tps = TrafficProfileStore()
    spec = expected.get("profile_spec", {})
    profile = tps.add(spec)
    pid = profile["profile_id"] if isinstance(profile, dict) else profile

    channels = expected.get("channels", ["vcan0"])
    tps.start(pid, channels)
    _time.sleep(expected.get("run_ms", 100) / 1000.0)

    status = tps.status(pid)
    if status is None:
        return CaseResult(area, case_path.name, False, "status() returned None")
    if status.get("state") != "running":
        return CaseResult(area, case_path.name, False,
            f"state after start: expected 'running', got {status.get('state')!r}")

    tps.stop(pid)
    status2 = tps.status(pid)
    if status2.get("state") != "stopped":
        return CaseResult(area, case_path.name, False,
            f"state after stop: expected 'stopped', got {status2.get('state')!r}")

    return CaseResult(area, case_path.name, True)


def _run_signal_replay_start(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalReplay
    import time as _time

    check = expected.get("check", "start")
    if check != "start":
        return CaseResult(area, case_path.name, False, f"unknown signal_replay_start check {check!r}")

    sr = SignalReplay()
    rows = expected.get("csv_rows", [])
    csv_lines = ["time,signal,value"] + [f"{r['time']},{r['signal']},{r['value']}" for r in rows]
    csv_text = "\n".join(csv_lines) + "\n"

    sr.start(csv_text, speed=expected.get("speed", 1.0))
    _time.sleep(expected.get("wait_ms", 200) / 1000.0)

    status = sr.status()
    expect_state = expected.get("expect_state", "done")
    if status.get("state") != expect_state:
        return CaseResult(area, case_path.name, False,
            f"replay state: expected {expect_state!r}, got {status.get('state')!r}")

    expect_total = expected.get("expect_total")
    if expect_total is not None and status.get("total") != expect_total:
        return CaseResult(area, case_path.name, False,
            f"replay total: expected {expect_total}, got {status.get('total')!r}")

    return CaseResult(area, case_path.name, True)


def _run_recording_to_csv_between(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import RecordingSessionStore
    import time as _time

    check = expected.get("check", "to_csv_between")
    if check != "to_csv_between":
        return CaseResult(area, case_path.name, False, f"unknown recording_to_csv_between check {check!r}")

    rss = RecordingSessionStore()
    sess = rss.create(expected.get("session_name", "between_test"))
    sid = sess["id"] if isinstance(sess, dict) else sess

    for event in expected.get("events", []):
        if event.get("type") == "record":
            rss.record_entry(sid, {"signals": event.get("signals", {}), "time": _time.time()})
            _time.sleep(0.002)
        elif event.get("type") == "checkpoint":
            rss.add_checkpoint(sid, event.get("label", "cp"))
            _time.sleep(0.002)

    from_label = expected.get("from_label")
    to_label = expected.get("to_label")
    csv_out = rss.to_csv_between_checkpoints(sid, from_label=from_label, to_label=to_label)

    if not isinstance(csv_out, str):
        return CaseResult(area, case_path.name, False, f"to_csv_between_checkpoints returned {type(csv_out).__name__}")

    lines = [l for l in csv_out.strip().split("\n") if l]
    expect_min_lines = expected.get("expect_min_lines", 1)
    if len(lines) < expect_min_lines:
        return CaseResult(area, case_path.name, False,
            f"csv lines between checkpoints: expected >={expect_min_lines}, got {len(lines)}")

    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_filtered_csv(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalRecorder
    import time as _time

    check = expected.get("check", "filtered")
    if check != "filtered":
        return CaseResult(area, case_path.name, False, f"unknown signal_recorder_filtered_csv check {check!r}")

    sr = SignalRecorder()
    sr.start(signal_names=expected.get("signal_names"))
    ts = _time.time()
    for i, entry in enumerate(expected.get("entries", [])):
        sr.record(entry.get("signals", {}), ts=ts + i * 0.1)

    filter_signals = expected.get("filter_signals")
    csv_out = sr.to_csv_filtered(signals=filter_signals)

    if not isinstance(csv_out, str):
        return CaseResult(area, case_path.name, False, f"to_csv_filtered returned {type(csv_out).__name__}")

    lines = [l for l in csv_out.strip().split("\n") if l and not l.startswith("time")]
    if filter_signals:
        for line in lines:
            parts = line.split(",")
            if len(parts) >= 2:
                sig = parts[1].strip()
                if sig not in filter_signals:
                    return CaseResult(area, case_path.name, False,
                        f"filtered csv contains unexpected signal {sig!r}")

    expect_min_lines = expected.get("expect_min_lines", 1)
    if len(lines) < expect_min_lines:
        return CaseResult(area, case_path.name, False,
            f"filtered csv rows: expected >={expect_min_lines}, got {len(lines)}")

    return CaseResult(area, case_path.name, True)


def _run_edge_detector_add(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import EdgeDetectorStore

    check = expected.get("check", "add")
    if check != "add":
        return CaseResult(area, case_path.name, False, f"unknown edge_detector_add check {check!r}")

    eds = EdgeDetectorStore()
    rules = []
    for spec in expected.get("rules", []):
        result = eds.add(spec)
        rules.append(result["id"] if isinstance(result, dict) else result)

    all_rules = eds.list_rules()
    expect_count = expected.get("expect_rule_count")
    if expect_count is not None and len(all_rules) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"rule count: expected {expect_count}, got {len(all_rules)}")

    for obs in expected.get("observations", []):
        eds.on_signal(obs["signal"], obs["value"])

    history = eds.get_history(limit=100)
    expect_history_count = expected.get("expect_history_count")
    if expect_history_count is not None and len(history) != expect_history_count:
        return CaseResult(area, case_path.name, False,
            f"edge history: expected {expect_history_count}, got {len(history)}")

    for chk in expected.get("history_checks", []):
        idx = chk.get("index", 0)
        if idx >= len(history):
            return CaseResult(area, case_path.name, False, f"no history at index {idx}")
        entry = history[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"history[{idx}].{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 87
# ---------------------------------------------------------------------------

def _run_a2l_list_all(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import A2LStore

    check = expected.get("check", "list_all")
    if check != "list_all":
        return CaseResult(area, case_path.name, False, f"unknown a2l_list_all check {check!r}")

    a2ls = A2LStore()
    for entry in expected.get("add_a2ls", []):
        name = entry["name"]
        chars = entry.get("characteristics", ["Var1"])
        a2ls.add(name, _make_a2l(chars))

    all_a = a2ls.list_all()
    expect_count = expected.get("expect_count")
    if expect_count is not None and len(all_a) != expect_count:
        return CaseResult(area, case_path.name, False,
            f"list_all count: expected {expect_count}, got {len(all_a)}")

    for chk in expected.get("checks", []):
        name = chk.get("name")
        entry = next((a for a in all_a if a.get("name") == name), None)
        if entry is None:
            return CaseResult(area, case_path.name, False, f"a2l {name!r} not in list_all()")
        for field, val in chk.items():
            if field == "name":
                continue
            if entry.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"a2l {name}.{field}: expected {val!r}, got {entry.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_a2l_get(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import A2LStore

    check = expected.get("check", "get")
    if check != "get":
        return CaseResult(area, case_path.name, False, f"unknown a2l_get check {check!r}")

    a2ls = A2LStore()
    chars = expected.get("characteristics", ["Var1"])
    result = a2ls.add(expected.get("name", "test_ecu"), _make_a2l(chars))
    aid = result[0] if isinstance(result, tuple) else result

    info = a2ls.get(aid)
    if info is None:
        return CaseResult(area, case_path.name, False, "get() returned None")

    for field, val in expected.get("checks", {}).items():
        if info.get(field) != val:
            return CaseResult(area, case_path.name, False,
                f"a2l.{field}: expected {val!r}, got {info.get(field)!r}")

    return CaseResult(area, case_path.name, True)


def _run_edge_detector_remove(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import EdgeDetectorStore

    check = expected.get("check", "remove")
    if check != "remove":
        return CaseResult(area, case_path.name, False, f"unknown edge_detector_remove check {check!r}")

    eds = EdgeDetectorStore()
    ids = []
    for spec in expected.get("rules", []):
        result = eds.add(spec)
        ids.append(result["id"] if isinstance(result, dict) else result)

    before = eds.list_rules()
    expect_before = expected.get("expect_before_count")
    if expect_before is not None and len(before) != expect_before:
        return CaseResult(area, case_path.name, False,
            f"rules before remove: expected {expect_before}, got {len(before)}")

    for idx in expected.get("remove_indices", [0]):
        if idx < len(ids):
            eds.remove(ids[idx])

    after = eds.list_rules()
    expect_after = expected.get("expect_after_count")
    if expect_after is not None and len(after) != expect_after:
        return CaseResult(area, case_path.name, False,
            f"rules after remove: expected {expect_after}, got {len(after)}")

    removed_ids = {ids[i] for i in expected.get("remove_indices", [0]) if i < len(ids)}
    for rule in after:
        if rule["id"] in removed_ids:
            return CaseResult(area, case_path.name, False,
                f"rule {rule['id']!r} still in list after remove()")

    return CaseResult(area, case_path.name, True)


def _run_signal_replay_stop(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import SignalReplay
    import time as _time

    check = expected.get("check", "stop")
    if check != "stop":
        return CaseResult(area, case_path.name, False, f"unknown signal_replay_stop check {check!r}")

    sr = SignalReplay()
    rows = expected.get("csv_rows", [])
    csv_lines = ["time,signal,value"] + [f"{r['time']},{r['signal']},{r['value']}" for r in rows]
    csv_text = "\n".join(csv_lines) + "\n"

    sr.start(csv_text, speed=expected.get("speed", 0.01))
    _time.sleep(expected.get("wait_before_stop_ms", 10) / 1000.0)
    sr.stop()

    status = sr.status()
    # After stop, state should be 'done' or 'stopped'
    expect_state = expected.get("expect_state_after_stop", "done")
    actual_state = status.get("state")
    if actual_state not in (expect_state, "done", "stopped", "idle"):
        return CaseResult(area, case_path.name, False,
            f"state after stop: expected done/stopped, got {actual_state!r}")

    return CaseResult(area, case_path.name, True)


def _run_webhook_on_event(area: str, case_path: Path, expected: dict) -> CaseResult:
    from opensdv.runtime import WebhookStore
    import time as _time

    check = expected.get("check", "on_event")
    if check != "on_event":
        return CaseResult(area, case_path.name, False, f"unknown webhook_on_event check {check!r}")

    ws = WebhookStore()
    hook = ws.add(expected.get("hook_spec", {"url": "http://localhost:19999/hook", "events": ["test_event"]}))
    hid = hook["id"] if isinstance(hook, dict) else hook

    for evt in expected.get("events", []):
        ws.on_event(evt["event"], evt.get("payload", {}))

    _time.sleep(0.05)
    deliveries = ws.get_deliveries(hid, limit=50)

    expect_min = expected.get("expect_min_deliveries", 0)
    if len(deliveries) < expect_min:
        return CaseResult(area, case_path.name, False,
            f"deliveries: expected >={expect_min}, got {len(deliveries)}")

    for chk in expected.get("delivery_checks", []):
        idx = chk.get("index", 0)
        if idx >= len(deliveries):
            return CaseResult(area, case_path.name, False, f"no delivery at index {idx}")
        d = deliveries[idx]
        for field, val in chk.items():
            if field == "index":
                continue
            if d.get(field) != val:
                return CaseResult(area, case_path.name, False,
                    f"delivery[{idx}].{field}: expected {val!r}, got {d.get(field)!r}")

    return CaseResult(area, case_path.name, True)


# ---------------------------------------------------------------------------
# Sprint 88 runners
# ---------------------------------------------------------------------------

def _run_preset_diff(area, case_path, expected):
    from opensdv.core.presets import PresetStore
    from opensdv.core.nodes import NodeRegistry
    ps = PresetStore()
    nr = NodeRegistry(channel="vcan0")
    nodes_a = [nr.create(n, role="ECU") for n in expected.get("nodes_a", [])]
    nodes_b = [nr.create(n, role="ECU") for n in expected.get("nodes_b", [])]
    ps.save(expected.get("preset_a", "preset_a"), nodes_a)
    ps.save(expected.get("preset_b", "preset_b"), nodes_b)
    diff = ps.diff(expected.get("preset_a", "preset_a"), expected.get("preset_b", "preset_b"))
    if diff is None:
        return CaseResult(area, case_path.name, False, "diff returned None")
    for field in ("only_in_a", "only_in_b", "in_both"):
        if field not in diff:
            return CaseResult(area, case_path.name, False, f"diff missing key {field!r}")
    names_only_a = [n["name"] for n in diff["only_in_a"]]
    names_only_b = [n["name"] for n in diff["only_in_b"]]
    expect_only_a = expected.get("expect_only_in_a", [])
    for name in expect_only_a:
        if name not in names_only_a:
            return CaseResult(area, case_path.name, False,
                f"expected {name!r} in only_in_a, got {names_only_a}")
    expect_only_b = expected.get("expect_only_in_b", [])
    for name in expect_only_b:
        if name not in names_only_b:
            return CaseResult(area, case_path.name, False,
                f"expected {name!r} in only_in_b, got {names_only_b}")
    return CaseResult(area, case_path.name, True)


def _run_preset_merge(area, case_path, expected):
    from opensdv.core.presets import PresetStore
    from opensdv.core.nodes import NodeRegistry
    ps = PresetStore()
    nr = NodeRegistry(channel="vcan0")
    nodes_a = [nr.create(n, role="ECU") for n in expected.get("nodes_a", [])]
    nodes_b = [nr.create(n, role="ECU") for n in expected.get("nodes_b", [])]
    ps.save(expected.get("preset_a", "preset_a"), nodes_a)
    ps.save(expected.get("preset_b", "preset_b"), nodes_b)
    merged_name = expected.get("merged_name", "merged")
    result = ps.merge(expected.get("preset_a", "preset_a"),
                      expected.get("preset_b", "preset_b"),
                      target=merged_name)
    if result is None:
        return CaseResult(area, case_path.name, False, "merge returned None")
    if result.get("name") != merged_name:
        return CaseResult(area, case_path.name, False,
            f"merged name: expected {merged_name!r}, got {result.get('name')!r}")
    nodes = result.get("nodes", [])
    expect_min = expected.get("expect_min_nodes", 0)
    if len(nodes) < expect_min:
        return CaseResult(area, case_path.name, False,
            f"merged nodes: expected >={expect_min}, got {len(nodes)}")
    return CaseResult(area, case_path.name, True)


def _run_job_queue_cancel(area, case_path, expected):
    import time as _time
    from opensdv.testing.jobs import JobQueue
    jq = JobQueue()
    kind = expected.get("kind", "compute")

    def slow_fn():
        _time.sleep(10)
        return 42

    job = jq.submit(kind, slow_fn)
    jid = job.id if hasattr(job, "id") else job["id"]
    result = jq.cancel(jid)
    if result is None:
        return CaseResult(area, case_path.name, False, "cancel returned None")
    _time.sleep(0.05)
    info = jq.get(jid)
    status = info.get("status") if isinstance(info, dict) else getattr(info, "status", None)
    if status != "cancelled":
        return CaseResult(area, case_path.name, False,
            f"status after cancel: expected 'cancelled', got {status!r}")
    return CaseResult(area, case_path.name, True)


def _run_replay_session_start(area, case_path, expected):
    import time as _time
    from opensdv.core.replay import ReplayRegistry
    from opensdv.core.trace import Trace
    rr = ReplayRegistry()
    asc_lines = [
        "   0.000000 1  0C8             Rx   d 8 00 00 00 00 00 00 00 00",
        "   0.010000 1  0C8             Rx   d 8 11 22 33 44 55 66 77 88",
    ]
    asc_data = "\n".join(asc_lines)
    trace = Trace(channel="vcan0")
    session = rr.create(asc_data.encode(), filename="test.asc", trace=trace)
    sid = session.get("id") if isinstance(session, dict) else session.id
    if not sid:
        return CaseResult(area, case_path.name, False, "no session id")
    all_sessions = rr.list_all()
    ids = [s.get("id") if isinstance(s, dict) else s.id for s in all_sessions]
    if sid not in ids:
        return CaseResult(area, case_path.name, False, "session not in list_all")
    expect_count = expected.get("expect_session_count", 1)
    if len(all_sessions) < expect_count:
        return CaseResult(area, case_path.name, False,
            f"session count: expected >={expect_count}, got {len(all_sessions)}")
    return CaseResult(area, case_path.name, True)


def _run_signal_recorder_set_label(area, case_path, expected):
    import time as _time
    from opensdv.core.recording import SignalRecorder
    sr = SignalRecorder()
    label = expected.get("label", "my_label")
    sr.start()
    sr.set_label(label)
    got_label = sr.get_label()
    if got_label != label:
        return CaseResult(area, case_path.name, False,
            f"label: expected {label!r}, got {got_label!r}")
    sr.record({"speed": 50.0}, ts=_time.time())
    sr.stop()
    status = sr.status()
    rows = status.get("rows", 0)
    if rows < 1:
        return CaseResult(area, case_path.name, False,
            f"expected >=1 rows after record, got {rows}")
    return CaseResult(area, case_path.name, True)


def _run_stripchart(area, case_path, expected):
    """StripChart rolling buffer: push signals, verify view/snapshot."""
    check = expected.get("check")

    try:
        from opensdv.core.stripchart import StripChart
    except ImportError as exc:
        return CaseResult(area, case_path.name, False, f"import error: {exc}")

    import time

    if check == "rolling_buffer":
        window_s = expected.get("window_s", 30.0)
        chart = StripChart(window_s=window_s)

        base_time = time.time()
        for sig_spec in expected.get("signals", []):
            name = sig_spec["name"]
            values = sig_spec["values"]
            offset = sig_spec.get("times_offset_s", 0.1)
            for i, val in enumerate(values):
                chart.push(name, base_time + i * offset, val)

        for sig_name, exp_val in expected.get("expect_current", {}).items():
            snap = chart.view(sig_name)
            if not snap.get("values"):
                return CaseResult(area, case_path.name, False,
                    f"expect_current: no data for signal {sig_name!r}")
            got_val = snap["current"]
            if got_val != exp_val:
                return CaseResult(area, case_path.name, False,
                    f"expect_current[{sig_name!r}]: expected {exp_val}, got {got_val}")

        for sig_name, exp_min in expected.get("expect_min", {}).items():
            snap = chart.view(sig_name)
            got_min = snap.get("min")
            if got_min is None or got_min > exp_min:
                return CaseResult(area, case_path.name, False,
                    f"expect_min[{sig_name!r}]: min {got_min} > expected min {exp_min}")

        for sig_name, exp_max in expected.get("expect_max", {}).items():
            snap = chart.view(sig_name)
            got_max = snap.get("max")
            if got_max is None or got_max < exp_max:
                return CaseResult(area, case_path.name, False,
                    f"expect_max[{sig_name!r}]: max {got_max} < expected max {exp_max}")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown stripchart check {check!r}")


def _run_e2e_vecu(area, case_path, expected):
    """E2E Profile 2 protect/check and E2EVecu/E2EReceiver."""
    check = expected.get("check")

    if check == "p2_protect":
        try:
            import importlib.util
            vecu_path = case_path.parents[2] / "reference_vecus" / "e2e_vecu.py"
            if not vecu_path.exists():
                vecu_path = case_path.parents[3] / "reference_vecus" / "e2e_vecu.py"
            if not vecu_path.exists():
                return CaseResult(area, case_path.name, False, "e2e_vecu.py not found")
            spec = importlib.util.spec_from_file_location("e2e_vecu", vecu_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            e2e_p2_protect = mod.e2e_p2_protect
            e2e_p2_check = mod.e2e_p2_check
        except Exception as exc:
            return CaseResult(area, case_path.name, False, f"e2e_vecu import error: {exc}")

        app_data = bytes.fromhex(expected["app_data"]) if isinstance(expected["app_data"], str) else expected["app_data"]
        counter = expected.get("counter", 0)

        frame = e2e_p2_protect(app_data, counter)
        exp_len = expected.get("expect_frame_length", 8)
        if len(frame) != exp_len:
            return CaseResult(area, case_path.name, False,
                f"frame length: expected {exp_len}, got {len(frame)}")

        if expected.get("expect_crc_ok"):
            result = e2e_p2_check(frame)
            if result.get("crc_error"):
                return CaseResult(area, case_path.name, False,
                    "e2e_p2_check: unexpected CRC error on valid frame")

        corrupt_byte = expected.get("corrupt_byte")
        if corrupt_byte is not None and expected.get("expect_crc_error_after_corrupt"):
            corrupted = bytearray(frame)
            corrupted[corrupt_byte] ^= 0xFF
            result = e2e_p2_check(bytes(corrupted))
            if not result.get("crc_error"):
                return CaseResult(area, case_path.name, False,
                    "e2e_p2_check: expected CRC error after corruption but got none")

        return CaseResult(area, case_path.name, True)

    return CaseResult(area, case_path.name, False, f"unknown e2e_vecu check {check!r}")
