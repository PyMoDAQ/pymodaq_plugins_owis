"""Dashboard extension to jog the actuators of the Dashboard with a USB gamepad."""
from qtpy import QtCore, QtWidgets

from pymodaq_gui import utils as gutils
from pymodaq_utils.config import GlobalConfig
from pymodaq_utils.logger import set_logger, get_module_name

from pymodaq.utils.custom_ext import CustomExt
from pymodaq_plugins_owis.hardware.gamepad import Gamepad
from pymodaq.utils.managers.modules import ModuleType

logger = set_logger(get_module_name(__file__))

# all the configurations (PyMoDAQ's packages and the one of your plugin package) are read from GlobalConfig, for
# instance: config('gui', 'style', 'theme')
config = GlobalConfig()

EXTENSION_NAME = 'Gamepad'  # the name that will be displayed in the extension list in the
# dashboard
CLASS_NAME = 'GamepadExtension'  # this should be the name of your class defined below

# axes and buttons of the gamepad (numbers given by pygame), each pair is (minus, plus)
PAD_X_AXIS = 0
PAD_Y_AXIS = 1
BUTTONS_LR = (4, 5)  # L, R
BUTTONS_YX = (3, 2)  # Y, X
BUTTON_STEP = 0  # A: switch between the fine and the coarse step
BUTTON_STOP = 1  # B: stop all the actuators, and no move while it is held

class GamepadExtension(CustomExt):

    # todo: if you wish to create custom Parameter and corresponding widgets. These will be
    # automatically added as children of self.settings. Morevover, the self.settings_tree will
    # render the widgets in a Qtree. If you wish to see it in your app, add is into a Dock
    params = [
        {'title': 'Actuators', 'name': 'actuators', 'type': 'group', 'children': [
            {'title': 'Pad left/right:', 'name': 'pad_x', 'type': 'list', 'limits': ['None']},
            {'title': 'Pad up/down:', 'name': 'pad_y', 'type': 'list', 'limits': ['None']},
            {'title': 'L / R buttons:', 'name': 'buttons_lr', 'type': 'list', 'limits': ['None']},
            {'title': 'Y / X buttons:', 'name': 'buttons_yx', 'type': 'list', 'limits': ['None']},
        ]},
        {'title': 'Step', 'name': 'step', 'type': 'group', 'children': [
            {'title': 'Fine:', 'name': 'fine', 'type': 'float', 'value': 0.01, 'min': 0.},
            {'title': 'Coarse:', 'name': 'coarse', 'type': 'float', 'value': 0.5, 'min': 0.},
            {'title': 'Coarse step used:', 'name': 'use_coarse', 'type': 'bool', 'value': False},
        ]},
    ]

    def __init__(self, parent: gutils.DockArea, dashboard):
        # also creates self.modules_manager for this extension, and the extension's own toolbar (named after the
        # class). Like the PyMoDAQ extensions (scan, sequencer...), no break is added before it
        super().__init__(parent, dashboard, add_toolbar_break=False)

        self._gamepad: Gamepad | None = None
        self._timer = QtCore.QTimer()
        self._timer.setInterval(100)  # ms
        self._timer.timeout.connect(self.poll_gamepad)
        self._buttons_before: set[int] = set()
        self.setup_ui()  # calls, in this order: setup_docks_and_widgets, setup_menus_and_toolbars,
        self.update_actuator_lists() # setup_actions, connect_things and do_things_after_ui_setup

    def update_actuator_lists(self):
        """Offer the actuators of the Dashboard's experiment in each list of the settings."""
        names = ['None'] + self.modules_manager.actuators_name
        for child in self.settings.child('actuators').children():
            child.setLimits(names)

    def setup_docks_and_widgets(self):
        """Method to be subclassed to setup the docks layout

        Examples
        --------
        >>>self.docks['ADock'] = gutils.Dock('ADock name')
        >>>self.dockarea.addDock(self.docks['ADock'])
        >>>self.docks['AnotherDock'] = gutils.Dock('AnotherDock name')
        >>>self.dockarea.addDock(self.docks['AnotherDock'''], 'bottom', self.docks['ADock'])

        See Also
        --------
        pyqtgraph.dockarea.Dock
        """
        # todo: create docks and add them here to hold your widgets. Here the settings tree in a dock
        self.docks['settings'] = gutils.Dock('Settings')
        self.dockarea.addDock(self.docks['settings'])
        self.docks['settings'].addWidget(self.settings_tree)

    def setup_menus_and_toolbars(self, menubar: QtWidgets.QMenuBar = None):
        """Non mandatory method to be subclassed in order to create menus and toolbars

        Examples
        --------
        >>>file_menu = self.add_menu('file', 'File', parent_menu=menubar)

        See Also
        --------
        pymodaq.utils.managers.action_manager.ActionManager
        """
        # adds a second toolbar, the Dashboard one: show/hide the Dashboard, load an experiment and a state
        self.create_dashboard_toolbar(add_break=False)

    def setup_actions(self):
        """Method where to create actions to be subclassed

        Examples
        --------
        >>> self.add_action('grab', 'Grab', 'camera', "Grab from camera", checkable=True)

        See Also
        --------
        ActionManager.add_action
        """
        self.add_action('activate', 'Activate', 'joystick', tip='Read the gamepad and jog the actuators',
                        checkable=True)

    def connect_things(self):
        """Connect actions and/or other widgets signal to methods"""
        self.connect_action('activate', self.activate)

    def activate(self, checked: bool):
        """Open the gamepad and start reading it, or stop and close it."""
        if checked:
            try:
                self._gamepad = Gamepad()
            except (ModuleNotFoundError, RuntimeError) as error:
                self.update_status(str(error))
                self.set_action_checked('activate', False)
                return
            self.update_status(f'Gamepad: {self._gamepad.name}')
            self._timer.start()
        else:
            self._timer.stop()
            if self._gamepad is not None:
                self._gamepad.close()
                self._gamepad = None

    @staticmethod
    def directions(axes: tuple[float, ...], buttons: set[int]) -> dict[str, int]:
        """Direction (-1, 0 or +1) asked for each group of the settings."""
        def from_buttons(pair):
            return int(pair[1] in buttons) - int(pair[0] in buttons)

        return {'pad_x': round(axes[PAD_X_AXIS]),
                'pad_y': -round(axes[PAD_Y_AXIS]),  # up gives -1 on the axis, +1 here
                'buttons_lr': from_buttons(BUTTONS_LR),
                'buttons_yx': from_buttons(BUTTONS_YX)}
    
    def poll_gamepad(self):
        """Called every 100 ms while the gamepad is active."""
        axes, buttons = self._gamepad.read()
        if BUTTON_STEP in buttons - self._buttons_before:
            use_coarse = not self.settings['step', 'use_coarse']
            self.settings.child('step', 'use_coarse').setValue(use_coarse)
        if BUTTON_STOP in buttons:
            if BUTTON_STOP not in self._buttons_before:
                for module in self.modules_manager.actuators_all:
                    module.stop_motion()
                self.update_status('All actuators stopped')
            self._buttons_before = buttons
            return
        self._buttons_before = buttons
        step = self.settings['step', 'coarse' if self.settings['step', 'use_coarse'] else 'fine']
        for group, direction in self.directions(axes, buttons).items():
            name = self.settings['actuators', group]
            if direction == 0 or name == 'None':
                continue
            module = self.modules_manager.get_mod_from_name(name, ModuleType.Actuator)
            if module is not None and module.move_done_bool:
                module.move_rel(direction * step)

    def do_things_after_experiment_set(self, experiment_name: str, show_dashboard: bool = None):
        """Called each time an experiment (the list of instruments) has been set in the Dashboard

        The base class updates self.modules_manager with the new instruments.
        """
        super().do_things_after_experiment_set(experiment_name, show_dashboard)
        self.update_actuator_lists()

    def value_changed(self, param):
        """ Actions to perform when one of the param's value in self.settings is changed from the
        user interface

        For instance:
        if param.name() == 'do_something':
            if param.value():
                print('Do something')
                self.settings.child('main_settings', 'something_done').setValue(False)

        Parameters
        ----------
        param: (Parameter) the parameter whose value just changed
        """
        pass

    def _quit_fun(self) -> bool:
        """Called when the extension is closed. Return True to let it quit, False to refuse (for instance while
        running). The base class returns None, which would prevent the extension from closing.
        """
        self.activate(False)
        return True


def main():
    """Run the extension on its own: loads a Dashboard (hidden), then the extension

    The Dashboard command line options apply, for instance ``-x EXPERIMENT_NAME -s STATE_NAME``
    """
    import sys
    from pymodaq_gui.qt_utils import mkQApp
    from pymodaq.dashboard import load_dashboard_with_arguments
    from pymodaq.utils.gui_utils.loader_utils import create_extension

    app = mkQApp('Gamepad')

    win, dashboard, _ = load_dashboard_with_arguments(show_dashboard=False,
                                                      load_extension=False,
                                                      )
    win.mainwindow.setVisible(False)

    win_ext, ext = create_extension(dashboard, GamepadExtension, show_extension=True)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
