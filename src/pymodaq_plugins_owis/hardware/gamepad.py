"""Wrapper around pygame to read the state of a USB gamepad."""


class Gamepad:
    """The axes and buttons of one gamepad, read with pygame.

    pygame is imported here and not at the top of the module, so that the package can be used without it
    (it is an optional dependency: pip install pymodaq_plugins_owis[gamepad]).
    """

    def __init__(self, index: int = 0):
        try:
            import pygame
        except ModuleNotFoundError:
            raise ModuleNotFoundError('pygame is needed for the gamepad: '
                                      'pip install pymodaq_plugins_owis[gamepad]') from None
        self._pygame = pygame
        pygame.init()
        pygame.joystick.init()
        if pygame.joystick.get_count() <= index:
            raise RuntimeError(f'no gamepad found at index {index}')
        self._pad = pygame.joystick.Joystick(index)
        self._pad.init()

    @property
    def name(self) -> str:
        return self._pad.get_name()

    def read(self) -> tuple[tuple[float, ...], set[int]]:
        """Return the values of the axes (from -1 to 1) and the indexes of the pressed buttons."""
        self._pygame.event.pump()
        axes = tuple(self._pad.get_axis(i) for i in range(self._pad.get_numaxes()))
        buttons = {i for i in range(self._pad.get_numbuttons()) if self._pad.get_button(i)}
        return axes, buttons

    def close(self):
        self._pygame.quit()