# -*- coding: utf-8 -*-
"""
依赖安装对话框
"""
import os
import subprocess
import sys
import threading
import ctypes
from importlib import metadata

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QCheckBox,
)

from core.env_checker import (
    get_base_package_names,
    get_install_specs,
    get_installable_packages,
    get_package_status_snapshot,
    get_runtime_package_names,
)


class DependencyInstallThread(QThread):
    """后台安装依赖。"""

    output = pyqtSignal(str)
    result_ready = pyqtSignal(dict)

    def __init__(self, install_plan, upgrade=False):
        super().__init__()
        self.install_plan = install_plan
        self.upgrade = upgrade

    def run(self):
        executed_commands = []
        last_command = []
        try:
            for index, step in enumerate(self.install_plan, start=1):
                command = list(step["command"])
                last_command = command
                executed_commands.append(command)
                self.output.emit(f"[步骤 {index}/{len(self.install_plan)}] {step['label']}")
                self.output.emit(f"执行命令: {' '.join(command)}")

                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                )

                if process.stdout:
                    for line in process.stdout:
                        text = line.rstrip()
                        if text:
                            self.output.emit(text)

                return_code = process.wait()
                if return_code != 0:
                    self.result_ready.emit(
                        {
                            "success": False,
                            "return_code": return_code,
                            "command": command,
                            "commands": executed_commands,
                            "failed_step": step,
                            "completed_steps": index - 1,
                        }
                    )
                    return

            self.result_ready.emit(
                {
                    "success": True,
                    "return_code": 0,
                    "command": last_command,
                    "commands": executed_commands,
                }
            )
        except Exception as error:
            self.result_ready.emit(
                {
                    "success": False,
                    "return_code": -1,
                    "command": last_command,
                    "commands": executed_commands,
                    "error": str(error),
                }
            )

class DependencyInstallerDialog(QDialog):
    """依赖安装器。"""

    status_changed = pyqtSignal()
    status_refresh_ready = pyqtSignal(dict, object)

    CATEGORY_TITLES = {
        "base": "基础模块",
        "optional": "扩展功能",
        "dev": "开发工具",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.package_definitions = get_installable_packages()
        self.package_checkboxes = {}
        self.package_status_labels = {}
        self.package_status_cache = {}
        self.install_thread = None
        self.status_thread = None
        self.status_refresh_in_progress = False
        self.status_refresh_token = 0
        self.outdated_status_loaded = False
        self.status_refresh_ready.connect(self.status_refresh_finished)
        self.init_ui()
        self.refresh_basic_statuses()
        self.request_status_refresh()

    def init_ui(self):
        self.setWindowTitle("环境与依赖")
        self.setMinimumSize(820, 680)
        self.setWindowModality(Qt.WindowModality.NonModal)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header_label = QLabel("选择要安装的模块。安装会使用当前正在运行本程序的 Python 环境。")
        header_label.setWordWrap(True)
        header_label.setStyleSheet("font-size: 13px; color: #2c3e50;")
        layout.addWidget(header_label)

        python_label = QLabel(f"当前 Python: {sys.executable}")
        python_label.setWordWrap(True)
        python_label.setStyleSheet("font-size: 12px; color: #7f8c8d;")
        layout.addWidget(python_label)

        self.summary_label = QLabel("正在加载模块状态...")
        self.summary_label.setStyleSheet("font-size: 12px; color: #7f8c8d;")
        layout.addWidget(self.summary_label)

        quick_actions_layout = QHBoxLayout()

        self.base_only_btn = QPushButton("基础模块（待处理）")
        self.base_only_btn.clicked.connect(self.select_base_packages)
        quick_actions_layout.addWidget(self.base_only_btn)

        self.runtime_btn = QPushButton("完整运行（待处理）")
        self.runtime_btn.clicked.connect(self.select_runtime_packages)
        quick_actions_layout.addWidget(self.runtime_btn)

        self.select_all_btn = QPushButton("全选待处理")
        self.select_all_btn.clicked.connect(self.select_all_packages)
        quick_actions_layout.addWidget(self.select_all_btn)

        self.select_missing_btn = QPushButton("仅缺失")
        self.select_missing_btn.clicked.connect(self.select_missing_packages)
        quick_actions_layout.addWidget(self.select_missing_btn)

        self.select_updates_btn = QPushButton("仅待更新")
        self.select_updates_btn.clicked.connect(self.select_updatable_packages)
        quick_actions_layout.addWidget(self.select_updates_btn)

        self.clear_btn = QPushButton("清空")
        self.clear_btn.clicked.connect(self.clear_selection)
        quick_actions_layout.addWidget(self.clear_btn)

        self.refresh_btn = QPushButton("刷新状态")
        self.refresh_btn.clicked.connect(self.refresh_statuses)
        quick_actions_layout.addWidget(self.refresh_btn)

        quick_actions_layout.addStretch()
        layout.addLayout(quick_actions_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setSpacing(10)

        grouped_packages = {"base": [], "optional": [], "dev": []}
        for package in self.package_definitions:
            grouped_packages[package["category"]].append(package)

        for category in ("base", "optional", "dev"):
            group_box = QGroupBox(self.CATEGORY_TITLES[category])
            group_layout = QGridLayout()
            group_layout.setColumnStretch(1, 1)
            row = 0

            for package in grouped_packages[category]:
                checkbox = QCheckBox(package["name"])
                checkbox.stateChanged.connect(self.update_install_button_state)
                desc_label = QLabel(package["description"])
                desc_label.setWordWrap(True)
                desc_label.setStyleSheet("font-size: 12px; color: #7f8c8d;")
                status_label = QLabel()
                status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                status_label.setMinimumWidth(170)

                self.package_checkboxes[package["name"]] = checkbox
                self.package_status_labels[package["name"]] = status_label

                group_layout.addWidget(checkbox, row, 0)
                group_layout.addWidget(desc_label, row, 1)
                group_layout.addWidget(status_label, row, 2)
                row += 1

            group_box.setLayout(group_layout)
            scroll_layout.addWidget(group_box)

        scroll_layout.addStretch()
        scroll_content.setLayout(scroll_layout)
        scroll_area.setWidget(scroll_content)
        layout.addWidget(scroll_area, 1)

        log_group = QGroupBox("安装日志")
        log_layout = QVBoxLayout()
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMinimumHeight(180)
        self.log_output.setStyleSheet("font-family: Consolas, monospace; font-size: 11px;")
        log_layout.addWidget(self.log_output)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        bottom_layout = QHBoxLayout()
        self.install_btn = QPushButton("安装选中模块")
        self.install_btn.clicked.connect(self.install_selected_packages)
        bottom_layout.addWidget(self.install_btn)

        self.close_btn = QPushButton("关闭")
        self.close_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(self.close_btn)

        bottom_layout.addStretch()
        layout.addLayout(bottom_layout)

        self.update_install_button_state()

    def _set_selected_package_names(self, package_names):
        target_names = set(package_names)
        for package in self.package_definitions:
            checkbox = self.package_checkboxes[package["name"]]
            checkbox.setChecked(package["name"] in target_names)
        self.update_install_button_state()

    def get_selected_package_names(self):
        """获取当前选择的模块名。"""
        return [
            package["name"]
            for package in self.package_definitions
            if self.package_checkboxes[package["name"]].isChecked()
        ]

    def get_missing_package_names(self):
        """获取当前缺失的模块名。"""
        return [
            package["name"]
            for package in self.package_definitions
            if not self.package_status_cache.get(package["name"], {}).get("installed", False)
        ]

    def get_updatable_package_names(self):
        """获取当前可更新的模块名。"""
        return [
            package["name"]
            for package in self.package_definitions
            if self.package_status_cache.get(package["name"], {}).get("outdated", False)
        ]

    def get_actionable_package_names(self):
        """获取缺失或待更新的模块名。"""
        actionable_names = []
        for package in self.package_definitions:
            status = self.package_status_cache.get(package["name"], {})
            if (not status.get("installed", False)) or status.get("outdated", False):
                actionable_names.append(package["name"])
        return actionable_names

    def refresh_statuses(self):
        """刷新各模块安装状态。"""
        self.refresh_basic_statuses()
        self.request_status_refresh()

    def refresh_basic_statuses(self):
        """快速刷新已安装/未安装状态，不阻塞界面。"""
        installed_count = 0
        outdated_count = 0
        missing_count = 0
        self.package_status_cache, _ = get_package_status_snapshot(include_outdated=False)
        self.outdated_status_loaded = False

        for package in self.package_definitions:
            status = self.package_status_cache.get(package["name"], {})
            installed = status.get("installed", False)
            installed_version = status.get("installed_version")
            outdated = status.get("outdated", False)
            latest_version = status.get("latest_version")
            status_label = self.package_status_labels[package["name"]]

            if not installed:
                status_label.setText("未安装")
                status_label.setStyleSheet("color: #e67e22; font-size: 12px; font-weight: bold;")
                missing_count += 1
            elif outdated and latest_version:
                status_label.setText(f"可更新 {installed_version} -> {latest_version}")
                status_label.setStyleSheet("color: #8e44ad; font-size: 12px; font-weight: bold;")
                installed_count += 1
                outdated_count += 1
            else:
                version_text = installed_version if installed_version else "-"
                status_label.setText(f"已安装 {version_text}")
                status_label.setStyleSheet("color: #27ae60; font-size: 12px; font-weight: bold;")
                installed_count += 1

        summary_text = (
            f"模块状态：已安装 {installed_count} / {len(self.package_definitions)}，"
            f"未安装 {missing_count}。"
            " 正在后台检查可更新模块，预设按钮默认只勾选待处理模块。"
        )
        self.summary_label.setText(summary_text)
        self.update_install_button_state()
        self.status_changed.emit()

    def request_status_refresh(self):
        """后台刷新可更新模块状态。"""
        if self.status_refresh_in_progress:
            return

        if self.install_thread is None:
            self.refresh_btn.setEnabled(False)
            self.select_updates_btn.setEnabled(False)
        self.status_refresh_in_progress = True
        self.status_refresh_token += 1
        current_token = self.status_refresh_token

        def worker():
            snapshot, outdated_error = get_package_status_snapshot(include_outdated=True)
            try:
                self.status_refresh_ready.emit(
                    {
                        "token": current_token,
                        "snapshot": snapshot,
                    },
                    outdated_error,
                )
            except RuntimeError:
                return

        self.status_thread = threading.Thread(target=worker, daemon=True)
        self.status_thread.start()

    def status_refresh_finished(self, payload, outdated_error):
        """合并后台刷新到的状态信息。"""
        if payload.get("token") != self.status_refresh_token:
            return

        self.status_thread = None
        self.status_refresh_in_progress = False
        self.package_status_cache = payload["snapshot"]
        self.outdated_status_loaded = True

        installed_count = 0
        outdated_count = 0
        missing_count = 0

        for package in self.package_definitions:
            status = self.package_status_cache.get(package["name"], {})
            installed = status.get("installed", False)
            installed_version = status.get("installed_version")
            outdated = status.get("outdated", False)
            latest_version = status.get("latest_version")
            status_label = self.package_status_labels[package["name"]]

            if not installed:
                status_label.setText("未安装")
                status_label.setStyleSheet("color: #e67e22; font-size: 12px; font-weight: bold;")
                missing_count += 1
            elif outdated and latest_version:
                status_label.setText(f"可更新 {installed_version} -> {latest_version}")
                status_label.setStyleSheet("color: #8e44ad; font-size: 12px; font-weight: bold;")
                installed_count += 1
                outdated_count += 1
            else:
                version_text = installed_version if installed_version else "-"
                status_label.setText(f"已安装 {version_text}")
                status_label.setStyleSheet("color: #27ae60; font-size: 12px; font-weight: bold;")
                installed_count += 1

        summary_text = (
            f"模块状态：已安装 {installed_count} / {len(self.package_definitions)}，"
            f"未安装 {missing_count}，可更新 {outdated_count}。"
            " 预设按钮默认只勾选待处理模块。"
        )
        if outdated_error:
            summary_text += " 更新状态获取失败时，仅能准确识别“已安装/未安装”。"

        self.summary_label.setText(summary_text)
        self.update_install_button_state()
        if self.install_thread is None:
            self.refresh_btn.setEnabled(True)
            self.select_updates_btn.setEnabled(True)
        self.status_changed.emit()

    def select_base_packages(self):
        """只选择基础运行模块。"""
        base_names = set(get_base_package_names())
        self._set_selected_package_names(
            [name for name in self.get_actionable_package_names() if name in base_names]
        )

    def select_runtime_packages(self):
        """选择完整运行模块。"""
        runtime_names = set(get_runtime_package_names())
        self._set_selected_package_names(
            [name for name in self.get_actionable_package_names() if name in runtime_names]
        )

    def select_all_packages(self):
        """选择全部模块。"""
        self._set_selected_package_names(self.get_actionable_package_names())

    def select_missing_packages(self):
        """仅选择当前缺失模块。"""
        self._set_selected_package_names(self.get_missing_package_names())

    def select_updatable_packages(self):
        """仅选择可更新模块。"""
        self._set_selected_package_names(self.get_updatable_package_names())

    def clear_selection(self):
        """清空选择。"""
        self._set_selected_package_names([])

    def update_install_button_state(self):
        """根据当前选择更新按钮状态。"""
        selected_names = self.get_selected_package_names()
        actionable_names = self.get_actionable_selected_package_names()
        has_selection = bool(selected_names)
        self.install_btn.setEnabled(bool(actionable_names) and self.install_thread is None)

        if not has_selection:
            self.install_btn.setText("安装/更新选中模块")
            return

        if any(self.package_status_cache.get(name, {}).get("outdated", False) for name in actionable_names):
            self.install_btn.setText("更新选中模块")
        else:
            self.install_btn.setText("安装选中模块")

    def get_actionable_selected_package_names(self):
        """返回当前选择里真正需要安装/更新的模块。"""
        actionable_names = []
        for name in self.get_selected_package_names():
            status = self.package_status_cache.get(name, {})
            if (not status.get("installed", False)) or status.get("outdated", False):
                actionable_names.append(name)
        return actionable_names

    def get_skipped_selected_package_names(self):
        """返回当前选择中已安装且无需更新的模块。"""
        skipped_names = []
        for name in self.get_selected_package_names():
            status = self.package_status_cache.get(name, {})
            if status.get("installed", False) and not status.get("outdated", False):
                skipped_names.append(name)
        return skipped_names

    def set_install_controls_enabled(self, enabled):
        """统一启停安装相关控件。"""
        for button in (
            self.base_only_btn,
            self.runtime_btn,
            self.select_all_btn,
            self.select_missing_btn,
            self.select_updates_btn,
            self.clear_btn,
            self.refresh_btn,
            self.close_btn,
        ):
            button.setEnabled(enabled)

        for checkbox in self.package_checkboxes.values():
            checkbox.setEnabled(enabled)

        self.install_btn.setEnabled(enabled and bool(self.get_selected_package_names()))

    def append_log(self, message):
        """追加日志文本。"""
        self.log_output.append(message)

    @staticmethod
    def _get_distribution_version(distribution_name: str) -> str | None:
        try:
            return metadata.version(distribution_name)
        except metadata.PackageNotFoundError:
            return None

    @staticmethod
    def _build_pip_install_command(packages, *, upgrade=False, extra_args=None):
        command = [sys.executable, "-m", "pip", "install"]
        if upgrade:
            command.append("--upgrade")
        if extra_args:
            command.extend(extra_args)
        command.extend(packages)
        return command

    def _build_install_plan(self, actionable_names, needs_upgrade):
        install_specs = get_install_specs(actionable_names)
        install_plan = []
        strategy_notes = []

        if install_specs:
            install_plan.append(
                {
                    "label": "安装选中模块",
                    "command": self._build_pip_install_command(install_specs, upgrade=needs_upgrade),
                    "failure_hint": "请查看该步骤日志输出，确认是网络、权限还是具体包冲突导致失败。",
                }
            )

        return install_plan, strategy_notes

    @staticmethod
    def _looks_like_permission_issue(log_text: str) -> bool:
        normalized = (log_text or "").lower()
        keywords = [
            "winerror 5",
            "拒绝访问",
            "access is denied",
            "permission denied",
        ]
        return any(keyword in normalized for keyword in keywords)

    @staticmethod
    def _looks_like_locked_cv2_issue(log_text: str) -> bool:
        normalized = (log_text or "").lower()
        return "cv2.pyd" in normalized or "\\cv2\\" in normalized or "/cv2/" in normalized

    def _retry_install_as_admin(self, command: list[str]) -> tuple[bool, str]:
        if sys.platform != "win32":
            return False, "当前平台不支持管理员权限重试。"
        if not command:
            return False, "缺少可重试的安装命令。"

        command_line = subprocess.list2cmdline(command)
        terminal_args = f'/k "{command_line}"'

        try:
            result = ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                "cmd.exe",
                terminal_args,
                None,
                1,
            )
        except Exception as error:
            return False, f"拉起管理员终端失败：{error}"

        if result <= 32:
            return False, f"拉起管理员终端失败，系统返回码：{result}"
        return True, "已在管理员终端中启动安装命令，请在该终端完成安装后回到本窗口点击“刷新状态”。"

    def install_selected_packages(self):
        """安装当前选中的模块。"""
        selected_names = self.get_selected_package_names()
        if not selected_names:
            QMessageBox.information(self, "提示", "请先选择要安装的模块")
            return

        actionable_names = self.get_actionable_selected_package_names()
        skipped_names = self.get_skipped_selected_package_names()

        if not actionable_names:
            QMessageBox.information(
                self,
                "无需处理",
                "当前选中的模块都已安装且无需更新，已跳过。",
            )
            return

        install_specs = get_install_specs(actionable_names)
        if not install_specs:
            QMessageBox.warning(self, "无法安装", "未找到对应的安装参数")
            return

        needs_upgrade = any(
            self.package_status_cache.get(name, {}).get("outdated", False)
            for name in actionable_names
        )

        action_lines = []
        for name in actionable_names:
            status = self.package_status_cache.get(name, {})
            if status.get("outdated", False):
                action_lines.append(
                    f"- 更新 {name}: {status.get('installed_version')} -> {status.get('latest_version')}"
                )
            else:
                action_lines.append(f"- 安装 {name}")

        skipped_text = ""
        if skipped_names:
            skipped_text = "\n\n以下模块已安装且无需更新，将自动跳过：\n" + "\n".join(
                f"- {name}" for name in skipped_names
            )

        reply = QMessageBox.question(
            self,
            "确认处理",
            "将执行以下操作：\n"
            + "\n".join(action_lines)
            + skipped_text
            + "\n\n安装完成后建议重启程序。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.log_output.clear()
        self.append_log("开始处理依赖...")
        if skipped_names:
            self.append_log("已跳过已安装且无需更新的模块: " + ", ".join(skipped_names))
        install_plan, strategy_notes = self._build_install_plan(actionable_names, needs_upgrade)
        if not install_plan:
            QMessageBox.warning(self, "无法安装", "未能生成有效的安装计划")
            return
        for note in strategy_notes:
            self.append_log(f"安装策略: {note}")
        self.set_install_controls_enabled(False)

        self.install_thread = DependencyInstallThread(install_plan, upgrade=needs_upgrade)
        self.install_thread.output.connect(self.append_log)
        self.install_thread.result_ready.connect(self.install_finished)
        self.install_thread.finished.connect(self.install_thread.deleteLater)
        self.install_thread.start()

    def install_finished(self, result):
        """安装结束后的收尾。"""
        self.install_thread = None
        self.set_install_controls_enabled(True)
        self.refresh_statuses()

        if result.get("success"):
            self.append_log("处理完成。")
            reply = QMessageBox.question(
                self,
                "处理完成",
                "依赖安装/更新完成。\n\n是否立即重启程序以加载新模块？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                QApplication.quit()
                os.execl(sys.executable, sys.executable, *sys.argv)
            return

        error_text = result.get("error")
        if error_text:
            self.append_log(f"安装失败: {error_text}")
        else:
            self.append_log(f"安装失败，退出码: {result.get('return_code')}")

        failed_step = result.get("failed_step") or {}
        if failed_step:
            self.append_log(f"失败步骤: {failed_step.get('label', '未知步骤')}")
            failure_hint = failed_step.get("failure_hint")
            if failure_hint:
                self.append_log("定位提示: " + failure_hint)

        log_text = self.log_output.toPlainText()
        permission_issue = self._looks_like_permission_issue(log_text)
        locked_cv2_issue = self._looks_like_locked_cv2_issue(log_text)

        if permission_issue and sys.platform == "win32":
            reason_lines = []
            if locked_cv2_issue:
                reason_lines.append(
                    "当前更像是 OpenCV 的 `cv2.pyd` 正在被当前程序或其他 Python 进程占用。"
                )
                reason_lines.append("这种情况下，单纯管理员权限不一定能解决，先完全关闭相关程序再重试更稳妥。")
            else:
                reason_lines.append("当前安装失败包含权限不足特征。")

            reason_lines.append("如果你仍想立即重试，可以让程序拉起一个管理员终端执行同一条安装命令。")

            reply = QMessageBox.question(
                self,
                "安装失败",
                "\n".join(reason_lines),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                ok, message = self._retry_install_as_admin(result.get("command", []))
                if ok:
                    self.append_log(message)
                    QMessageBox.information(self, "已启动管理员重试", message)
                    return
                self.append_log(message)
                QMessageBox.warning(self, "管理员重试失败", message)
                return

        QMessageBox.warning(
            self,
            "安装失败",
            (
                "依赖安装失败。"
                f"{'\\n失败步骤：' + failed_step.get('label', '') if failed_step else ''}"
                f"{'\\n定位提示：' + failed_step.get('failure_hint', '') if failed_step and failed_step.get('failure_hint') else ''}"
                "\n\n若日志包含 `WinError 5` 或 `cv2.pyd`，通常需要先关闭占用 OpenCV 的程序，再重试；必要时可在管理员终端执行安装命令。"
            ),
        )

    def closeEvent(self, event):
        """安装中禁止关闭窗口。"""
        if self.install_thread is not None:
            QMessageBox.information(self, "请稍候", "依赖正在安装中，请等待当前安装完成。")
            event.ignore()
            return
        event.accept()
