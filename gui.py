"""Pygame GUI for the Honor of Kings Drafting Assistant.

This module implements three screens:
    1. Side Selection — user chooses blue or red side
    2. Draft Screen — main ban/pick phase with hero grid, dual-row filters,
       recommendations with star badges, and search functionality
    3. Results Screen — final team lineups, strength comparison, counter map
"""
from __future__ import annotations
import os
import time
import math
import random

import pygame

from graph import HeroGraph, HeroNode
from draft_engine import DraftState, DraftBot

# ─── Window ───
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

# ─── Colors ───
BACKGROUND = (26, 26, 46)
PANEL_BG = (22, 33, 62)
GOLD = (200, 170, 110)
GOLD_DARK = (160, 138, 78)
BLUE_SIDE = (30, 144, 255)
RED_SIDE = (231, 76, 60)
BANNED_OVERLAY = (44, 44, 44)
AVAILABLE_BG = (58, 58, 92)
HOVER_BG = (74, 74, 124)
SELECTED_BG = (90, 90, 140)
TEXT_PRIMARY = (255, 255, 255)
TEXT_SECONDARY = (160, 160, 176)
CONFIRM_DISABLED = (80, 80, 100)
SEARCH_BG = (42, 42, 76)
RECOMMENDED_GOLD = (255, 215, 0)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

# Role fallback colors
ROLE_COLORS = {
    3: (74, 144, 217),  # Tank
    1: (212, 168, 67),  # Fighter
    2: (155, 89, 182),  # Mage
    4: (231, 76, 60),   # Assassin
    5: (230, 126, 34),  # Marksman
    6: (46, 204, 113),  # Support
}

ROLE_MAP = {1: 'Fighter', 2: 'Mage', 3: 'Tank', 4: 'Assassin', 5: 'Marksman', 6: 'Support'}

# ─── Layout ───
PANEL_WIDTH = 180
HEADER_HEIGHT = 60
FILTER_HEIGHT = 60
BOTTOM_HEIGHT = 165
GRID_X = PANEL_WIDTH
GRID_Y = HEADER_HEIGHT + FILTER_HEIGHT
GRID_W = SCREEN_WIDTH - 2 * PANEL_WIDTH
GRID_H = SCREEN_HEIGHT - HEADER_HEIGHT - FILTER_HEIGHT - BOTTOM_HEIGHT

# Hero card
CARD_W = 103
CARD_H = 82
ICON_SIZE = 62
CARD_COLS = 8
CARD_ROW_GAP = 4
CARD_COL_GAP = 12

# Assets
ICON_DIR = os.path.join(os.path.dirname(__file__), 'assets', 'hero_icons')

# Bot thinking delay
BOT_DELAY_MIN = 0.8
BOT_DELAY_MAX = 1.2


class SearchBox:
    """Encapsulates the search box logic, including event handling and rendering."""
    rect: pygame.Rect
    color_inactive: tuple[int, int, int]
    color_active: tuple[int, int, int]
    text_color: tuple[int, int, int]
    font: pygame.font.Font
    text: str
    active: bool
    clear_rect: pygame.Rect

    def __init__(self, rect: pygame.Rect, font: pygame.font.Font) -> None:
        """Initialize the search box with position, dimensions, and font."""
        self.rect = rect
        self.color_inactive = (60, 60, 60)
        self.color_active = (100, 200, 255)
        self.text_color = (255, 255, 255)
        self.font = font
        self.text = ""
        self.active = False
        self.clear_rect = pygame.Rect(self.rect.right - 18, self.rect.y + 2, 16, 16)

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Process Pygame events for the search box."""
        text_changed = False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.active = True
                pygame.key.start_text_input()
                if self.text and self.clear_rect.collidepoint(event.pos):
                    self.text = ""
                    text_changed = True
            else:
                self.active = False
                pygame.key.stop_text_input()

        if self.active:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_BACKSPACE:
                    self.text = self.text[:-1]
                    text_changed = True
                elif event.key == pygame.K_ESCAPE:
                    self.text = ""
                    self.active = False
                    pygame.key.stop_text_input()
                    text_changed = True
            elif event.type == pygame.TEXTINPUT:
                self.text += event.text
                text_changed = True

        return text_changed

    def draw(self, screen: pygame.Surface) -> None:
        """Render the search box based on its active state."""
        color = self.color_active if self.active else self.color_inactive
        width = 2 if self.active else 1
        pygame.draw.rect(screen, SEARCH_BG, self.rect, border_radius=4)
        pygame.draw.rect(screen, color, self.rect, width, border_radius=4)

        if self.text:
            txt_surface = self.font.render(self.text, True, self.text_color)
            x_surf = self.font.render('X', True, TEXT_SECONDARY)
            screen.blit(x_surf, x_surf.get_rect(center=self.clear_rect.center))
        else:
            txt_surface = self.font.render('Search hero...', True, TEXT_SECONDARY)

        y_offset = self.rect.y + (self.rect.h - txt_surface.get_height()) // 2
        screen.blit(txt_surface, (self.rect.x + 6, y_offset))


class App:
    """Main application class handling the pygame window, rendering, and UI states."""
    graph: HeroGraph
    state: DraftState | None
    bot: DraftBot
    screen: pygame.Surface
    clock: pygame.time.Clock
    current_screen: str
    font_large: pygame.font.Font
    font_medium: pygame.font.Font
    font_small: pygame.font.Font
    font_tiny: pygame.font.Font
    background_image: pygame.Surface
    selected_hero: str | None
    role_filter: int
    position_filter: str
    scroll_offset: int
    recommendations: list[tuple[str, float, list[str]]]
    hero_icons: dict[tuple[int, int], pygame.Surface]
    search_box: SearchBox
    bot_thinking: bool
    bot_think_start: float
    bot_think_delay: float
    bot_choice: str | None
    transition_active: bool
    transition_alpha: float
    transition_speed: float
    transition_target_screen: str
    transition_surface: pygame.Surface
    star_badge_surface: pygame.Surface

    def __init__(self, graph: HeroGraph) -> None:
        """Initialize the app with the given hero graph and setup UI components."""
        pygame.init()
        pygame.mixer.init()

        music_path = os.path.join(os.path.dirname(__file__), 'assets', 'bgmusic.mp3')
        if os.path.exists(music_path):
            pygame.mixer.music.load(music_path)
            pygame.mixer.music.play(-1)

        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption('Honor of Kings Draft Simulator')
        self.clock = pygame.time.Clock()

        self.graph = graph
        self.state = None
        self.bot = DraftBot()
        self.current_screen = 'side_select'

        self._init_fonts()
        self._init_assets()
        self._init_ui_state()
        self._init_bot_and_transition_state()

    def _init_fonts(self) -> None:
        """Initialize all fonts used in the application."""
        self.font_large = pygame.font.SysFont('arial', 30, bold=True)
        self.font_medium = pygame.font.SysFont('arial', 22)
        self.font_small = pygame.font.SysFont('arial', 16)
        self.font_tiny = pygame.font.SysFont('arial', 12)

    def _init_assets(self) -> None:
        """Initialize external assets like background images and star badges."""
        bg_path = os.path.join(os.path.dirname(__file__), 'assets', 'hero_icons', 'background.png')
        if os.path.exists(bg_path):
            img = pygame.image.load(bg_path)
            self.background_image = pygame.transform.smoothscale(
                img, (SCREEN_WIDTH, SCREEN_HEIGHT)
            )
        else:
            self.background_image = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            self.background_image.fill(BACKGROUND)

        self.star_badge_surface = pygame.Surface((20, 20), pygame.SRCALPHA)
        points = []
        r_out, r_in = 8, 3
        center_x, center_y = 10, 10
        for i in range(10):
            angle = -math.pi / 2 + i * (math.pi / 5)
            r = r_out if i % 2 == 0 else r_in
            x = center_x + r * math.cos(angle)
            y = center_y + r * math.sin(angle)
            points.append((x, y))

        pygame.draw.polygon(self.star_badge_surface, RECOMMENDED_GOLD, points)

    def _init_ui_state(self) -> None:
        """Initialize filters, lists, and search box elements."""
        self.selected_hero = None
        self.role_filter = 0
        self.position_filter = ''
        self.scroll_offset = 0
        self.recommendations = []
        self.hero_icons = {}

        box_rect = pygame.Rect(SCREEN_WIDTH - PANEL_WIDTH - 210, HEADER_HEIGHT + 4, 200, 20)
        self.search_box = SearchBox(box_rect, self.font_tiny)

    def _init_bot_and_transition_state(self) -> None:
        """Initialize states for bot actions and screen transitions."""
        self.bot_thinking = False
        self.bot_think_start = 0.0
        self.bot_think_delay = 0.0
        self.bot_choice = None

        self.transition_active = False
        self.transition_alpha = 0.0
        self.transition_speed = 0.0
        self.transition_target_screen = ''
        self.transition_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.transition_surface.fill(BLACK)

    def _trigger_transition(self, target_screen: str, duration: float = 0.3) -> None:
        """Trigger a smooth fade transition to the specified target screen."""
        self.transition_target_screen = target_screen
        frames = duration * 60.0
        self.transition_speed = 255.0 / frames
        self.transition_active = True
        self.transition_alpha = 0.0

    def run(self) -> None:
        """Main game loop handling events, updates, and rendering."""
        running = True
        while running:
            self.clock.tick(60)
            running = self._handle_events()
            self._update_logic()
            self._render_frame()

        pygame.quit()

    def _handle_events(self) -> bool:
        """Process pygame events and return True if the game is still running."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if self.transition_active and event.type in (
                    pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION,
                    pygame.KEYDOWN, pygame.MOUSEWHEEL):
                continue

            if self.current_screen == 'side_select':
                self._handle_side_select_event(event)
            elif self.current_screen == 'draft':
                self._handle_draft_event(event)
            elif self.current_screen == 'results':
                self._handle_results_event(event)

        return True

    def _update_logic(self) -> None:
        """Update game state like bot turns and transitions."""
        if self.bot_thinking:
            self._update_bot_turn()

        if self.transition_active:
            self.transition_alpha += self.transition_speed

            if self.transition_alpha >= 255.0 and self.transition_speed > 0:
                self.transition_alpha = 255.0
                self.current_screen = self.transition_target_screen
                self.transition_speed = -self.transition_speed
            elif self.transition_alpha <= 0.0 and self.transition_speed < 0:
                self.transition_alpha = 0.0
                self.transition_active = False

    def _render_frame(self) -> None:
        """Render the current frame and manage screen blitting."""
        self.screen.fill(BACKGROUND)

        if self.current_screen == 'side_select':
            self._draw_side_select()
        elif self.current_screen == 'draft':
            self._draw_draft()
        elif self.current_screen == 'results':
            self._draw_results()

        if self.transition_active:
            self.transition_surface.set_alpha(int(self.transition_alpha))
            self.screen.blit(self.transition_surface, (0, 0))

        pygame.display.flip()

    # ═══════════════════════════════════════════════════════════════════
    # Screen 1: Side Selection
    # ═══════════════════════════════════════════════════════════════════

    def _draw_side_select(self) -> None:
        """Draw the side selection screen."""
        self.screen.blit(self.background_image, (0, 0))

        title = self.font_large.render('HONOR OF KINGS DRAFT SIMULATOR', True, GOLD)
        title_rect = title.get_rect(centerx=SCREEN_WIDTH // 2, y=120)
        self.screen.blit(title, title_rect)

        line_y = title_rect.bottom + 10
        pygame.draw.line(self.screen, GOLD,
                         (SCREEN_WIDTH // 2 - 200, line_y),
                         (SCREEN_WIDTH // 2 + 200, line_y), 2)

        self._draw_side_button('BLUE SIDE', BLUE_SIDE, 'Blue picks first', -160)
        self._draw_side_button('RED SIDE', RED_SIDE, 'Red picks second', 160)

    def _draw_side_button(self, label: str, color: tuple[int, int, int],
                          sub_text: str, offset_x: int) -> None:
        """Draw a single side selection button."""
        rect = pygame.Rect(0, 0, 190, 120)
        rect.center = (SCREEN_WIDTH // 2 + offset_x, 350)
        mouse_pos = pygame.mouse.get_pos()
        hover = rect.collidepoint(mouse_pos)
        border_w = 4 if hover else 2

        pygame.draw.rect(self.screen, color, rect, border_radius=8)
        pygame.draw.rect(self.screen, GOLD, rect, border_w, border_radius=8)

        text = self.font_medium.render(label, True, WHITE)
        self.screen.blit(text, text.get_rect(center=rect.center))

        sub = self.font_small.render(sub_text, True, TEXT_SECONDARY)
        self.screen.blit(sub, sub.get_rect(centerx=rect.centerx, top=rect.bottom + 8))

    def _handle_side_select_event(self, event: pygame.event.Event) -> None:
        """Handle events on the side selection screen."""
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return

        mouse_pos = event.pos
        blue_rect = pygame.Rect(0, 0, 240, 120)
        blue_rect.center = (SCREEN_WIDTH // 2 - 160, 350)
        red_rect = pygame.Rect(0, 0, 240, 120)
        red_rect.center = (SCREEN_WIDTH // 2 + 160, 350)

        if blue_rect.collidepoint(mouse_pos):
            self._start_draft('blue')
        elif red_rect.collidepoint(mouse_pos):
            self._start_draft('red')

    def _start_draft(self, user_side: str) -> None:
        """Initialize the draft and trigger the transition to the draft screen."""
        self.state = DraftState(user_side)
        self.selected_hero = None
        self.role_filter = 0
        self.position_filter = ''
        self.search_box.text = ''
        self.search_box.active = False
        pygame.key.stop_text_input()
        self.scroll_offset = 0
        self.recommendations = []

        self._trigger_transition('draft', 0.3)

        if self.state.is_bot_turn():
            self._start_bot_turn()

    # ═══════════════════════════════════════════════════════════════════
    # Screen 2: Draft Screen
    # ═══════════════════════════════════════════════════════════════════

    def _draw_draft(self) -> None:
        """Draw the main draft screen."""
        self._draw_header()
        self._draw_side_panel('blue', 0)
        self._draw_side_panel('red', SCREEN_WIDTH - PANEL_WIDTH)
        self._draw_filter_bar()
        self._draw_hero_grid()
        self._draw_bottom_bar()

    def _draw_header(self) -> None:
        """Draw the header bar with phase indicator."""
        pygame.draw.rect(self.screen, PANEL_BG,
                         (0, 0, SCREEN_WIDTH, HEADER_HEIGHT))

        title = self.font_medium.render('DRAFT SIMULATOR', True, GOLD)
        self.screen.blit(title, (15, 18))

        phase_text = self._get_phase_text()
        phase_surf = self.font_small.render(phase_text, True, TEXT_PRIMARY)
        phase_rect = phase_surf.get_rect(center=(SCREEN_WIDTH // 2, HEADER_HEIGHT // 2))
        self.screen.blit(phase_surf, phase_rect)

        if self.state and not self.state.is_draft_complete:
            _, side = self.state.get_current_turn()
            color = BLUE_SIDE if side == 'blue' else RED_SIDE
            pygame.draw.circle(self.screen, color,
                               (SCREEN_WIDTH - 30, HEADER_HEIGHT // 2), 12)

    def _get_phase_text(self) -> str:
        """Return the phase indicator text for the header."""
        if self.state is None or self.state.is_draft_complete:
            return 'Draft Complete!'

        action, _ = self.state.get_current_turn()
        is_user = self.state.is_user_turn()

        if action == 'ban':
            ban_count = len(self.state.blue_bans) + len(self.state.red_bans)
            remaining = 10 - ban_count
            who = 'Your turn to ban' if is_user else 'Opponent is banning...'
            phase_num = '1' if ban_count < 6 else '2'
            return f'BAN PHASE {phase_num} — {who} ({remaining} bans left)'

        who = 'Your turn to pick!' if is_user else 'Opponent is picking...'
        return f'PICK PHASE — {who}'

    def _draw_side_panel(self, side: str, x: int) -> None:
        """Draw a side panel (blue or red) showing bans and picks."""
        assert self.state is not None
        pygame.draw.rect(self.screen, PANEL_BG,
                         (x, HEADER_HEIGHT, PANEL_WIDTH,
                          SCREEN_HEIGHT - HEADER_HEIGHT - BOTTOM_HEIGHT))

        bans = self.state.blue_bans if side == 'blue' else self.state.red_bans
        picks = self.state.blue_picks if side == 'blue' else self.state.red_picks
        side_color = BLUE_SIDE if side == 'blue' else RED_SIDE

        self._draw_panel_bans(bans, x)
        self._draw_panel_picks(picks, side, side_color, x)

    def _draw_panel_bans(self, bans: list[str], x: int) -> None:
        """Draw the banned heroes section in a side panel."""
        ban_label = self.font_tiny.render('BAN', True, GOLD)
        self.screen.blit(ban_label, (x + 10, HEADER_HEIGHT + 5))
        ban_y = HEADER_HEIGHT + 22

        for i in range(5):
            col = i % 3
            row = i // 3
            slot_x = x + 10 + col * 52
            slot_y = ban_y + row * 52
            slot_rect = pygame.Rect(slot_x, slot_y, 48, 48)

            if i < len(bans):
                self._draw_single_ban_slot(bans[i], slot_x, slot_y, slot_rect)
            else:
                pygame.draw.rect(self.screen, GOLD, slot_rect, 1, border_radius=4)

    def _draw_single_ban_slot(self, ban_name: str, x: int, y: int, rect: pygame.Rect) -> None:
        """Draw a single ban slot with a hero or skip placeholder."""
        if ban_name == 'SKIP':
            pygame.draw.rect(self.screen, (40, 40, 40), rect, border_radius=4)
            skipped_text = self.font_tiny.render("SKIPPED", True, (150, 150, 150))
            self.screen.blit(skipped_text, skipped_text.get_rect(center=rect.center))
            return

        hero = self.graph.get_node(ban_name)
        if hero:
            icon = self._get_hero_icon(hero.ename, 40)
            grey_icon = icon.copy()
            grey_icon.fill((100, 100, 100), special_flags=pygame.BLEND_MULT)
            self.screen.blit(grey_icon, (x + 4, y + 4))

            cross_surf = pygame.Surface((48, 48), pygame.SRCALPHA)
            red_alpha = (255, 0, 0, 200)
            pygame.draw.line(cross_surf, red_alpha, (4, 4), (44, 44), 4)
            pygame.draw.line(cross_surf, red_alpha, (44, 4), (4, 44), 4)
            self.screen.blit(cross_surf, (x, y))

    def _draw_panel_picks(self, picks: list[str], side: str, color: tuple[int, int, int],
                          x: int) -> None:
        """Draw the picked heroes section in a side panel."""
        assert self.state is not None
        pick_y = HEADER_HEIGHT + 137
        pick_label = self.font_tiny.render('PICK', True, GOLD)
        self.screen.blit(pick_label, (x + 10, pick_y))
        slot_y = pick_y + 18

        for i in range(5):
            slot_rect = pygame.Rect(x + 10, slot_y + i * 52, PANEL_WIDTH - 20, 48)
            is_current = False

            if not self.state.is_draft_complete:
                action, turn_side = self.state.get_current_turn()
                if action == 'pick' and turn_side == side and i == len(picks):
                    is_current = True

            if i < len(picks):
                self._draw_single_pick_slot(picks[i], color, slot_rect)
            elif is_current:
                pulse = abs((pygame.time.get_ticks() % 1000) / 500.0 - 1.0)
                border_color = (
                    int(GOLD[0] * (0.5 + 0.5 * pulse)),
                    int(GOLD[1] * (0.5 + 0.5 * pulse)),
                    int(GOLD[2] * (0.5 + 0.5 * pulse))
                )
                pygame.draw.rect(self.screen, border_color, slot_rect, 2, border_radius=4)
            else:
                pygame.draw.rect(self.screen, GOLD, slot_rect, 1, border_radius=4)

    def _draw_single_pick_slot(self, pick_name: str, color: tuple[int, int, int],
                               rect: pygame.Rect) -> None:
        """Draw a single hero pick slot."""
        hero = self.graph.get_node(pick_name)
        if hero:
            pygame.draw.rect(self.screen, color, rect, 2, border_radius=4)
            icon = self._get_hero_icon(hero.ename, 40)
            self.screen.blit(icon, (rect.x + 4, rect.y + 4))

            disp_name = hero.eng_name if hero.eng_name else hero.id_name
            name_surf = self.font_tiny.render(disp_name, True, TEXT_PRIMARY)
            self.screen.blit(name_surf, (rect.x + 48, rect.y + 16))

    def _draw_filter_bar(self) -> None:
        """Draw the filter bar containing role filters, position filters, and the search box."""
        bar_y = HEADER_HEIGHT
        bar_x = PANEL_WIDTH
        bar_w = SCREEN_WIDTH - 2 * PANEL_WIDTH

        pygame.draw.rect(self.screen, PANEL_BG,
                         (bar_x, bar_y, bar_w, FILTER_HEIGHT))

        roles = [(0, 'All'), (3, 'Tank'), (2, 'Mage'), (4, 'Assassin'),
                 (5, 'Marksman'), (1, 'Fighter'), (6, 'Support')]
        self._draw_filter_buttons(roles, self.role_filter, bar_x + 10, bar_y + 4)

        positions = [('', 'All'), ('top', 'Top'), ('mid', 'Mid'), ('bot', 'Bot'),
                     ('jungle', 'Jungle'), ('support', 'Support')]
        self._draw_filter_buttons(positions, self.position_filter, bar_x + 10, bar_y + 32)

        self.search_box.draw(self.screen)

    def _draw_filter_buttons(self, filters: list[tuple[int | str, str]],
                             active_val: int | str, start_x: int, start_y: int) -> None:
        """Draw a row of filter buttons."""
        btn_w, btn_h = 75, 25
        btn_x = start_x

        for val, label in filters:
            rect = pygame.Rect(btn_x, start_y, btn_w, btn_h)
            is_active = active_val == val
            bg = GOLD if is_active else AVAILABLE_BG
            fg = BLACK if is_active else GOLD
            pygame.draw.rect(self.screen, bg, rect, border_radius=4)
            text = self.font_tiny.render(label, True, fg)
            self.screen.blit(text, text.get_rect(center=rect.center))
            btn_x += btn_w + 6

    def _get_filtered_heroes(self) -> list[str]:
        """Return a sorted list of hero id_names matching current filters and search text."""
        all_nodes = self.graph.get_all_nodes()
        result = []

        for name, node in all_nodes.items():
            if self.role_filter != 0 and self.role_filter not in node.roles:
                continue

            if self.position_filter != '' and self.position_filter not in node.positions:
                continue

            if self.search_box.text:
                query = self.search_box.text.lower()
                if (query not in node.id_name.lower()
                        and query not in node.cname.lower()
                        and query not in node.eng_name.lower()):
                    continue

            result.append(name)

        def sort_key(n: str) -> tuple[int, int]:
            nd = self.graph.get_node(n)
            return (nd.roles[0] if nd.roles else 0, nd.ename)

        result.sort(key=sort_key)
        return result

    def _draw_hero_grid(self) -> None:
        """Draw the scrollable hero grid matching active filters and search terms."""
        assert self.state is not None
        heroes = self._get_filtered_heroes()

        sets = {
            'banned': set(self.state.blue_bans + self.state.red_bans),
            'picked_blue': set(self.state.blue_picks),
            'picked_red': set(self.state.red_picks),
            'recommended': {r[0] for r in self.recommendations}
        }
        sets['picked'] = sets['picked_blue'] | sets['picked_red']

        mouse_pos = pygame.mouse.get_pos()
        grid_rect = pygame.Rect(GRID_X, GRID_Y, GRID_W, GRID_H)
        self.screen.set_clip(grid_rect)

        visible_rows = GRID_H // (CARD_H + CARD_ROW_GAP)
        start_index = self.scroll_offset * CARD_COLS
        end_index = start_index + visible_rows * CARD_COLS

        for i, hero_name in enumerate(heroes[start_index:end_index]):
            col = i % CARD_COLS
            row = i // CARD_COLS
            card_x = GRID_X + 6 + col * (CARD_W + CARD_COL_GAP)
            card_y = GRID_Y + 2 + row * (CARD_H + CARD_ROW_GAP)
            card_rect = pygame.Rect(card_x, card_y, CARD_W, CARD_H)

            self._draw_single_hero_card(hero_name, card_rect, mouse_pos, sets)

        self.screen.set_clip(None)

    def _draw_single_hero_card(self, hero_name: str, card_rect: pygame.Rect,
                               mouse_pos: tuple[int, int], sets: dict[str, set[str]]) -> None:
        """Draw a single hero card in the selection grid."""
        hero = self.graph.get_node(hero_name)
        if hero is None:
            return

        flags = {
            'is_banned': hero_name in sets['banned'],
            'is_picked': hero_name in sets['picked'],
            'is_selected': hero_name == self.selected_hero,
            'is_hovered': card_rect.collidepoint(mouse_pos),
            'is_recommended': hero_name in sets['recommended']
        }

        bg = self._get_card_bg_color(flags)
        pygame.draw.rect(self.screen, bg, card_rect, border_radius=4)
        self._draw_card_borders(card_rect, flags)

        self._draw_card_icon(card_rect, hero, flags, sets['picked_blue'])
        self._draw_card_text(card_rect, hero, flags)

        if flags['is_recommended'] and not flags['is_banned'] and not flags['is_picked']:
            star_rect = self.star_badge_surface.get_rect(
                bottomright=(card_rect.right - 2, card_rect.bottom - 2))
            self.screen.blit(self.star_badge_surface, star_rect)

    def _get_card_bg_color(self, flags: dict[str, bool]) -> tuple[int, int, int]:
        """Determine background color for a card based on its status."""
        if flags['is_banned'] or flags['is_picked']:
            return BANNED_OVERLAY
        if flags['is_selected']:
            return SELECTED_BG
        if flags['is_hovered']:
            return HOVER_BG
        return AVAILABLE_BG

    def _draw_card_borders(self, card_rect: pygame.Rect, flags: dict[str, bool]) -> None:
        """Draw borders and glow effects around a hero card."""
        if flags['is_selected']:
            pygame.draw.rect(self.screen, GOLD, card_rect, 2, border_radius=4)
        elif flags['is_recommended'] and not flags['is_banned'] and not flags['is_picked']:
            pulse = abs((pygame.time.get_ticks() % 1000) / 500.0 - 1.0)
            glow = (int(255 * (0.6 + 0.4 * pulse)), int(215 * (0.6 + 0.4 * pulse)), 0)
            pygame.draw.rect(self.screen, glow, card_rect, 2, border_radius=4)
        elif flags['is_hovered'] and not flags['is_banned'] and not flags['is_picked']:
            pygame.draw.rect(self.screen, GOLD, card_rect, 1, border_radius=4)

    def _draw_card_icon(self, card_rect: pygame.Rect, hero: HeroNode,
                        flags: dict[str, bool], picked_blue: set[str]) -> None:
        """Draw the hero icon with potential banned/picked overlays."""
        icon = self._get_hero_icon(hero.ename, ICON_SIZE)
        if flags['is_banned'] or flags['is_picked']:
            icon = icon.copy()
            icon.fill((80, 80, 80), special_flags=pygame.BLEND_MULT)

        icon_x = card_rect.x + (CARD_W - ICON_SIZE) // 2
        icon_y = card_rect.y + 2
        self.screen.blit(icon, (icon_x, icon_y))

        if flags['is_banned']:
            pygame.draw.line(self.screen, RED_SIDE, (icon_x, icon_y),
                             (icon_x + ICON_SIZE, icon_y + ICON_SIZE), 2)
            pygame.draw.line(self.screen, RED_SIDE, (icon_x + ICON_SIZE, icon_y),
                             (icon_x, icon_y + ICON_SIZE), 2)

        if flags['is_picked']:
            overlay_color = (*BLUE_SIDE, 80) if hero.id_name in picked_blue else (*RED_SIDE, 80)
            overlay = pygame.Surface((ICON_SIZE, ICON_SIZE), pygame.SRCALPHA)
            overlay.fill(overlay_color)
            self.screen.blit(overlay, (icon_x, icon_y))

    def _draw_card_text(self, card_rect: pygame.Rect, hero: HeroNode,
                        flags: dict[str, bool]) -> None:
        """Draw the hero name underneath the icon."""
        name_color = TEXT_SECONDARY if (flags['is_banned'] or flags['is_picked']) else TEXT_PRIMARY
        disp_name = hero.eng_name if hero.eng_name else hero.id_name
        name_surf = self.font_tiny.render(disp_name, True, name_color)
        name_rect = name_surf.get_rect(centerx=card_rect.centerx,
                                       top=card_rect.y + ICON_SIZE + 4)

        if name_surf.get_width() > CARD_W - 4:
            name_surf = pygame.transform.chop(
                name_surf, (CARD_W - 8, 0, name_surf.get_width() - CARD_W + 8, 0))

        self.screen.blit(name_surf, name_rect)

    def _draw_bottom_bar(self) -> None:
        """Draw the bottom bar with recommendations/status, warnings, and confirm button."""
        if self.state is None:
            return

        bar_y = SCREEN_HEIGHT - BOTTOM_HEIGHT
        pygame.draw.rect(self.screen, PANEL_BG, (0, bar_y, SCREEN_WIDTH, BOTTOM_HEIGHT))

        if self.state.is_draft_complete:
            text = self.font_medium.render('Draft complete!', True, GOLD)
            self.screen.blit(text, (PANEL_WIDTH + 20, bar_y + 28))
        elif self.bot_thinking:
            dots = '.' * (1 + (pygame.time.get_ticks() // 400) % 3)
            text = self.font_medium.render(f'Opponent is thinking{dots}', True, TEXT_SECONDARY)
            self.screen.blit(text, (PANEL_WIDTH + 20, bar_y + 28))
        elif self.state.is_user_turn():
            action, side = self.state.get_current_turn()
            if action == 'ban':
                text = self.font_medium.render('Select a hero to ban', True, TEXT_SECONDARY)
                self.screen.blit(text, (PANEL_WIDTH + 20, bar_y + 28))
            else:
                self._draw_recommendations(bar_y)
                if self.selected_hero:
                    team = self.state.blue_picks if side == 'blue' else self.state.red_picks
                    self._draw_conflict_warning(team, bar_y)

        self._draw_confirm_button(bar_y)

    def _draw_conflict_warning(self, team: list[str], bar_y: int) -> None:
        """Render a warning if the chosen hero causes a position conflict."""
        if not self.selected_hero:
            return

        clean_team = [h for h in team if h != 'SKIP']
        can_fit = self.bot._can_fit_in_team(self.selected_hero, clean_team, self.graph)

        if not can_fit and (pygame.time.get_ticks() // 400) % 2 == 0:
            warning_text = "Warning: Position Conflict!"
            warning_surf = self.font_medium.render(warning_text, True, (255, 200, 0))
            warning_x = SCREEN_WIDTH - PANEL_WIDTH - 280
            warning_rect = warning_surf.get_rect(centerx=warning_x, centery=bar_y + 40)
            self.screen.blit(warning_surf, warning_rect)

    def _draw_recommendations(self, bar_y: int) -> None:
        """Draw recommendation cards in the bottom bar."""
        if not self.recommendations:
            text = self.font_medium.render(
                'No recommendations — pick freely!', True, TEXT_SECONDARY
            )
            self.screen.blit(text, (PANEL_WIDTH + 20, bar_y + 8))
            return

        label = self.font_medium.render('Recommended:', True, GOLD)
        self.screen.blit(label, (PANEL_WIDTH + 10, bar_y + 15))

        mouse_pos = pygame.mouse.get_pos()
        x_cord = PANEL_WIDTH + 15

        for rec in self.recommendations:
            self._draw_single_recommendation(rec, (x_cord, bar_y), mouse_pos)
            x_cord += 250

    def _draw_single_recommendation(self, rec_data: tuple[str, float, list[str]],
                                    pos: tuple[int, int], mouse_pos: tuple[int, int]) -> None:
        """Draw a single recommendation card with tooltip logic."""
        hero = self.graph.get_node(rec_data[0])
        if hero is None:
            return

        card_rect = pygame.Rect(pos[0], pos[1] + 80, 200, 70)

        icon = self._get_hero_icon(hero.ename, 50)
        self.screen.blit(icon, (pos[0], pos[1] + 82))

        disp_name = hero.eng_name if hero.eng_name else hero.id_name
        name_surf = self.font_small.render(disp_name, True, GOLD)
        self.screen.blit(name_surf, (pos[0] + 60, pos[1] + 82))

        score_surf = self.font_small.render(f'Score: {rec_data[1]:.1f}', True, TEXT_SECONDARY)
        self.screen.blit(score_surf, (pos[0] + 60, pos[1] + 102))

        if card_rect.collidepoint(mouse_pos):
            self._draw_recommendation_tooltip(rec_data[2], pos[0], pos[1])

    def _draw_recommendation_tooltip(self, reasons: list[str], x_cord: int, bar_y: int) -> None:
        """Render the reasoning text when hovering over a recommendation."""
        pygame.draw.rect(self.screen, GOLD,
                         pygame.Rect(x_cord - 2, bar_y + 75, 204, 65),
                         1, border_radius=4)
        if reasons:
            tooltip_text = ' | '.join(reasons)
            tooltip_surf = self.font_small.render(tooltip_text, True, TEXT_PRIMARY)
            tw = tooltip_surf.get_width() + 16
            tooltip_rect = pygame.Rect(x_cord, bar_y + 45, tw, 24)
            pygame.draw.rect(self.screen, PANEL_BG, tooltip_rect, border_radius=4)
            pygame.draw.rect(self.screen, GOLD, tooltip_rect, 1, border_radius=4)
            self.screen.blit(tooltip_surf, (x_cord + 8, bar_y + 45))

    def _draw_confirm_button(self, bar_y: int) -> None:
        """Draw the dynamic Confirm / Skip Ban button."""
        if self.state is None:
            return

        btn_rect = pygame.Rect(SCREEN_WIDTH - PANEL_WIDTH - 170, bar_y + 80, 160, 50)
        is_hover = btn_rect.collidepoint(pygame.mouse.get_pos())

        is_active_draft = not self.state.is_draft_complete
        is_user_turn = is_active_draft and self.state.is_user_turn() and not self.bot_thinking
        is_ban_phase = is_active_draft and self.state.get_current_turn()[0] == 'ban'

        btn_style = self._get_button_style(is_user_turn, is_ban_phase)
        button_text, base_color, hover_color, text_color, enabled = btn_style

        color = hover_color if (is_hover and enabled) else base_color
        pygame.draw.rect(self.screen, color, btn_rect, border_radius=5)

        if enabled and button_text == "CONFIRM":
            pygame.draw.rect(self.screen, hover_color, btn_rect, 2, border_radius=5)

        text_surf = self.font_medium.render(button_text, True, text_color)
        self.screen.blit(text_surf, text_surf.get_rect(center=btn_rect.center))

    def _get_button_style(self, is_user_turn: bool,
                          is_ban_phase: bool) -> tuple[str, tuple, tuple, tuple, bool]:
        """Determine styling attributes for the confirm button."""
        if not is_user_turn:
            return ("CONFIRM", CONFIRM_DISABLED, CONFIRM_DISABLED, TEXT_SECONDARY, False)

        if self.selected_hero is not None:
            return ("CONFIRM", GOLD, GOLD_DARK, BLACK, True)

        if is_ban_phase:
            return ("SKIP BAN", (200, 30, 30), (255, 50, 50), WHITE, True)

        return ("CONFIRM", CONFIRM_DISABLED, CONFIRM_DISABLED, TEXT_SECONDARY, False)

    def _handle_draft_event(self, event: pygame.event.Event) -> None:
        """Handle events on the draft screen."""
        if self.state is None or self.state.is_draft_complete:
            if self.state and self.state.is_draft_complete:
                self._trigger_transition('results', 0.5)
            return

        if self.bot_thinking:
            return

        if self.search_box.handle_event(event):
            self.scroll_offset = 0

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._handle_draft_click(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            self._handle_draft_scroll(event.y)
        elif (event.type == pygame.KEYDOWN and not self.search_box.active
              and event.key == pygame.K_ESCAPE):
            self.scroll_offset = 0

    def _handle_draft_click(self, pos: tuple[int, int]) -> None:
        """Route mouse click based on coordinates."""
        assert self.state is not None
        x, y = pos

        if HEADER_HEIGHT <= y < HEADER_HEIGHT + FILTER_HEIGHT:
            self._handle_filter_click(x, y)
            return

        if GRID_X <= x < GRID_X + GRID_W and GRID_Y <= y < GRID_Y + GRID_H:
            self._handle_grid_click(x, y)
            return

        bar_y = SCREEN_HEIGHT - BOTTOM_HEIGHT
        if y >= bar_y:
            self._handle_bottom_bar_click(x, y, bar_y)
            return

    def _handle_filter_click(self, x: int, y: int) -> None:
        """Handle clicks on role/position filter buttons."""
        bar_x = PANEL_WIDTH
        btn_w, btn_h = 75, 25

        roles = [(0, 'All'), (3, 'Tank'), (2, 'Mage'), (4, 'Assassin'),
                 (5, 'Marksman'), (1, 'Fighter'), (6, 'Support')]
        btn_x = bar_x + 10
        btn_y = HEADER_HEIGHT + 4
        for role_id, _ in roles:
            rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
            if rect.collidepoint(x, y):
                self.role_filter = role_id
                self.scroll_offset = 0
                return
            btn_x += btn_w + 6

        positions = [('', 'All'), ('top', 'Top'), ('mid', 'Mid'), ('bot', 'Bot'),
                     ('jungle', 'Jungle'), ('support', 'Support')]
        btn_x = bar_x + 10
        btn_y = HEADER_HEIGHT + 32
        for pos_id, _ in positions:
            rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
            if rect.collidepoint(x, y):
                self.position_filter = pos_id
                self.scroll_offset = 0
                return
            btn_x += btn_w + 6

    def _handle_grid_click(self, x: int, y: int) -> None:
        """Handle clicks on hero cards in the grid."""
        assert self.state is not None
        if not self.state.is_user_turn():
            return

        heroes = self._get_filtered_heroes()
        banned = set(self.state.blue_bans + self.state.red_bans)
        picked = set(self.state.blue_picks + self.state.red_picks)

        start_index = self.scroll_offset * CARD_COLS
        col = (x - GRID_X - 6) // (CARD_W + CARD_COL_GAP)
        row = (y - GRID_Y - 2) // (CARD_H + CARD_ROW_GAP)

        if 0 <= col < CARD_COLS:
            index = start_index + row * CARD_COLS + col
            if 0 <= index < len(heroes):
                hero_name = heroes[index]
                if hero_name not in banned and hero_name not in picked:
                    self.selected_hero = hero_name

    def _handle_bottom_bar_click(self, x: int, y: int, bar_y: int) -> None:
        """Handle clicks on the bottom bar (recommendations and confirm)."""
        assert self.state is not None
        btn_rect = pygame.Rect(SCREEN_WIDTH - PANEL_WIDTH - 170, bar_y + 80, 160, 50)

        if btn_rect.collidepoint(x, y) and self.state.is_user_turn():
            self._handle_confirm_click()
            return

        if self.state.get_phase() == 'pick' and self.state.is_user_turn():
            self._handle_recommendation_click(x, y, bar_y)

    def _handle_confirm_click(self) -> None:
        """Process a confirmed selection or skip action."""
        assert self.state is not None
        if self.selected_hero is not None:
            self._confirm_selection()
            return

        if self.state.get_current_turn()[0] == 'ban':
            self.selected_hero = 'SKIP'
            self._confirm_selection()

    def _handle_recommendation_click(self, x: int, y: int, bar_y: int) -> None:
        """Process a click on a recommendation card."""
        assert self.state is not None
        x_cord = PANEL_WIDTH + 15
        for hero_name, _, _ in self.recommendations:
            card_rect = pygame.Rect(x_cord, bar_y + 80, 200, 70)
            if card_rect.collidepoint(x, y):
                banned = set(self.state.blue_bans + self.state.red_bans)
                picked = set(self.state.blue_picks + self.state.red_picks)
                if hero_name not in banned and hero_name not in picked:
                    self.selected_hero = hero_name
                return
            x_cord += 250

    def _handle_draft_scroll(self, scroll_y: int) -> None:
        """Handle mouse wheel scroll on the hero grid."""
        heroes = self._get_filtered_heroes()
        total_rows = (len(heroes) + CARD_COLS - 1) // CARD_COLS
        visible_rows = GRID_H // (CARD_H + CARD_ROW_GAP)
        max_scroll = max(0, total_rows - visible_rows)

        self.scroll_offset -= scroll_y
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

    def _confirm_selection(self) -> None:
        """Confirm the current hero selection (ban or pick)."""
        if self.selected_hero is None or self.state is None:
            return

        action, _ = self.state.get_current_turn()
        if action == 'ban':
            self.state.ban_hero(self.selected_hero)
        else:
            self.state.pick_hero(self.selected_hero)

        self.selected_hero = None

        if self.state.is_draft_complete:
            self._trigger_transition('results', 0.5)
        elif self.state.is_bot_turn():
            self._start_bot_turn()
        else:
            self._update_recommendations()

    def _start_bot_turn(self) -> None:
        """Start the bot's thinking phase (with artificial delay)."""
        self.bot_thinking = True
        self.bot_think_start = time.time()
        self.bot_think_delay = random.uniform(BOT_DELAY_MIN, BOT_DELAY_MAX)
        self.bot_choice = None

    def _update_bot_turn(self) -> None:
        """Update bot thinking state; execute bot action when delay is done."""
        if not self.bot_thinking or self.state is None:
            return

        elapsed = time.time() - self.bot_think_start

        if self.bot_choice is None:
            action, _ = self.state.get_current_turn()
            if action == 'ban':
                self.bot_choice = self.bot.choose_ban(self.state, self.graph)
            else:
                self.bot_choice = self.bot.choose_pick(self.state, self.graph)

        if elapsed >= self.bot_think_delay and self.bot_choice is not None:
            action, _ = self.state.get_current_turn()
            if action == 'ban':
                self.state.ban_hero(self.bot_choice)
            else:
                self.state.pick_hero(self.bot_choice)

            self.bot_thinking = False
            self.bot_choice = None

            if self.state.is_draft_complete:
                self._trigger_transition('results', 0.5)
            elif self.state.is_bot_turn():
                self._start_bot_turn()
            else:
                self._update_recommendations()

    def _update_recommendations(self) -> None:
        """Update recommendations and translate internal IDs to display names."""
        assert self.state is not None
        if not (self.state.is_user_turn() and self.state.get_phase() == 'pick'):
            self.recommendations = []
            return

        raw_recs = self.bot.get_recommendations(self.state, self.graph)
        replacements = self._get_name_replacements()
        self.recommendations = self._format_recommendations(raw_recs, replacements)

    def _get_name_replacements(self) -> list[tuple[str, str]]:
        """Fetch and sort translation replacements for internal IDs."""
        replacements = []
        for node in self.graph.get_all_nodes().values():
            disp = node.eng_name if node.eng_name else node.id_name
            replacements.append((node.id_name.lower(), disp))

        replacements.sort(key=lambda x: len(x[0]), reverse=True)
        return replacements

    def _format_recommendations(self, raw_recs: list[tuple[str, float, list[str]]],
                                replacements: list[tuple[str, str]]) -> list[tuple]:
        """Format the recommendation reason strings using display names."""
        formatted = []
        for hero_name, score, reasons in raw_recs:
            new_reasons = []
            for r in reasons:
                new_reasons.append(self._format_single_reason(r, replacements))
            formatted.append((hero_name, score, new_reasons))
        return formatted

    def _format_single_reason(self, reason: str, replacements: list[tuple[str, str]]) -> str:
        """Apply translation replacements to a single recommendation reason."""
        formatted = f" {reason} "
        for id_lower, disp in replacements:
            for form in (id_lower, id_lower.capitalize(), id_lower.title()):
                formatted = formatted.replace(f" {form} ", f" {disp} ")
                for punc in (',', '.', ';', ':', '!', ')'):
                    formatted = formatted.replace(f" {form}{punc} ", f" {disp}{punc} ")
        return formatted.strip()

    # ═══════════════════════════════════════════════════════════════════
    # Screen 3: Results
    # ═══════════════════════════════════════════════════════════════════

    def _draw_results(self) -> None:
        """Draw the results screen with team lineups and strength comparison."""
        pygame.draw.rect(self.screen, PANEL_BG,
                         (0, 0, SCREEN_WIDTH, HEADER_HEIGHT))
        title = self.font_large.render('DRAFT RESULTS', True, GOLD)
        self.screen.blit(title, (20, 14))

        btn_rect = pygame.Rect(SCREEN_WIDTH - 170, 10, 150, 40)
        pygame.draw.rect(self.screen, GOLD, btn_rect, border_radius=6)
        btn_text = self.font_medium.render('Play Again', True, BLACK)
        self.screen.blit(btn_text, btn_text.get_rect(center=btn_rect.center))

        if self.state is None:
            return

        blue_team = self.state.blue_picks
        red_team = self.state.red_picks

        blue_strength = self.bot.compute_team_strength(blue_team, red_team, self.graph)
        red_strength = self.bot.compute_team_strength(red_team, blue_team, self.graph)

        self._draw_strength_bars(blue_strength, red_strength)

        self._draw_team_row(blue_team, 'BLUE TEAM', BLUE_SIDE, 210)
        self._draw_team_row(red_team, 'RED TEAM', RED_SIDE, 370)

        self._draw_counter_map(blue_team, red_team, 520)

    def _draw_strength_bars(self, blue_strength: float, red_strength: float) -> None:
        """Draw the strength comparison bars."""
        y = 80
        max_strength = max(blue_strength, red_strength, 1.0)
        bar_max_w = 400

        label = self.font_medium.render('BLUE TEAM', True, BLUE_SIDE)
        self.screen.blit(label, (60, y))
        val = self.font_small.render(f'Strength: {blue_strength:.1f}', True, TEXT_PRIMARY)
        self.screen.blit(val, (60, y + 25))
        blue_w = int(blue_strength / max_strength * bar_max_w) if blue_strength > 0 else 0
        pygame.draw.rect(self.screen, BLUE_SIDE,
                         (60, y + 48, blue_w, 16), border_radius=3)
        pygame.draw.rect(self.screen, TEXT_SECONDARY,
                         (60, y + 48, bar_max_w, 16), 1, border_radius=3)

        rx = SCREEN_WIDTH - 60 - bar_max_w
        label = self.font_medium.render('RED TEAM', True, RED_SIDE)
        self.screen.blit(label, (rx, y))
        val = self.font_small.render(f'Strength: {red_strength:.1f}', True, TEXT_PRIMARY)
        self.screen.blit(val, (rx, y + 25))
        red_w = int(red_strength / max_strength * bar_max_w) if red_strength > 0 else 0
        pygame.draw.rect(self.screen, RED_SIDE,
                         (rx, y + 48, red_w, 16), border_radius=3)
        pygame.draw.rect(self.screen, TEXT_SECONDARY,
                         (rx, y + 48, bar_max_w, 16), 1, border_radius=3)

    def _draw_team_row(self, team: list[str], label: str,
                       color: tuple[int, int, int], y: int) -> None:
        """Draw a row of hero cards for one team."""
        team_label = self.font_medium.render(label, True, color)
        self.screen.blit(team_label, (60, y))

        card_w, card_h = 96, 110
        icon_sz = 64
        start_x = (SCREEN_WIDTH - 5 * card_w - 4 * 20) // 2

        for i, hero_name in enumerate(team):
            rect = pygame.Rect(start_x + i * (card_w + 20), y + 25, card_w, card_h)
            self._draw_team_hero_card(hero_name, rect, icon_sz, color)

    def _draw_team_hero_card(self, hero_name: str, rect: pygame.Rect,
                             icon_sz: int, color: tuple[int, int, int]) -> None:
        """Draw a single hero card in the results team lineup."""
        hero = self.graph.get_node(hero_name)
        if hero is None:
            return

        pygame.draw.rect(self.screen, AVAILABLE_BG, rect, border_radius=6)
        pygame.draw.rect(self.screen, color, rect, 2, border_radius=6)

        icon = self._get_hero_icon(hero.ename, icon_sz)
        self.screen.blit(icon, (rect.x + (rect.w - icon_sz) // 2, rect.y + 4))

        disp_name = hero.eng_name if hero.eng_name else hero.id_name
        name_surf = self.font_tiny.render(disp_name, True, TEXT_PRIMARY)
        self.screen.blit(name_surf,
                         name_surf.get_rect(centerx=rect.centerx,
                                            top=rect.y + icon_sz + 6))

        if hero.positions:
            display_text = '/'.join(p.capitalize() for p in sorted(hero.positions))
        else:
            display_text = ROLE_MAP.get(hero.roles[0], '?') if hero.roles else '?'

        role_surf = self.font_tiny.render(display_text, True, TEXT_SECONDARY)
        self.screen.blit(role_surf,
                         role_surf.get_rect(centerx=rect.centerx,
                                            top=rect.y + icon_sz + 20))

    def _draw_counter_map(self, blue_team: list[str], red_team: list[str],
                          y: int) -> None:
        """Draw the counter relationship map between the two teams."""
        label = self.font_medium.render('COUNTER MAP', True, GOLD)
        self.screen.blit(label, label.get_rect(centerx=SCREEN_WIDTH // 2, top=y))

        map_y = y + 30
        blue_x = 300
        red_x = SCREEN_WIDTH - 300
        spacing = 30

        blue_pos = self._draw_map_team_column(blue_team, (blue_x, map_y, spacing),
                                              BLUE_SIDE, 'right')
        red_pos = self._draw_map_team_column(red_team, (red_x, map_y, spacing),
                                             RED_SIDE, 'left')

        self._draw_map_arrows(blue_team, red_team, blue_pos, red_pos)

    def _draw_map_team_column(self, team: list[str], pos_config: tuple[int, int, int],
                              color: tuple[int, int, int], align: str) -> dict[str, tuple]:
        """Draw a single column of hero names in the counter map."""
        x, start_y, spacing = pos_config
        positions = {}
        for i, name in enumerate(team):
            hero_node = self.graph.get_node(name)
            disp_name = hero_node.eng_name if hero_node and hero_node.eng_name else name
            py = start_y + i * spacing
            surf = self.font_small.render(disp_name, True, color)

            if align == 'right':
                self.screen.blit(surf, (x - surf.get_width(), py))
                positions[name] = (x + 5, py + 7)
            else:
                self.screen.blit(surf, (x, py))
                positions[name] = (x - 5, py + 7)
        return positions

    def _draw_map_arrows(self, blue_team: list[str], red_team: list[str],
                         blue_pos: dict, red_pos: dict) -> None:
        """Draw counter arrows between the two teams."""
        for blue_hero in blue_team:
            counters = self.graph.get_counters(blue_hero)
            for red_hero in red_team:
                if red_hero in counters:
                    weight = counters[red_hero]
                    thickness = max(1, min(4, int(weight / 2)))
                    self._draw_smooth_line(BLUE_SIDE, blue_pos[blue_hero],
                                           red_pos[red_hero], thickness)
                    self._draw_arrowhead(blue_pos[blue_hero], red_pos[red_hero], BLUE_SIDE)

        for red_hero in red_team:
            counters = self.graph.get_counters(red_hero)
            for blue_hero in blue_team:
                if blue_hero in counters:
                    weight = counters[blue_hero]
                    thickness = max(1, min(4, int(weight / 2)))
                    self._draw_smooth_line(RED_SIDE, red_pos[red_hero],
                                           blue_pos[blue_hero], thickness)
                    self._draw_arrowhead(red_pos[red_hero], blue_pos[blue_hero], RED_SIDE)

    def _draw_arrowhead(self, start: tuple[float, float], end: tuple[float, float],
                        color: tuple[int, int, int]) -> None:
        """Draw a small arrowhead at the end point of a line."""
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.sqrt(dx * dx + dy * dy)
        if length == 0:
            return
        udx, udy = dx / length, dy / length
        size = 8
        px = end[0] - udx * size - udy * size * 0.5
        py = end[1] - udy * size + udx * size * 0.5
        qx = end[0] - udx * size + udy * size * 0.5
        qy = end[1] - udy * size - udx * size * 0.5
        pygame.draw.polygon(self.screen, color,
                            [end, (int(px), int(py)), (int(qx), int(qy))])

    def _draw_smooth_line(self, color: tuple[int, int, int],
                          start: tuple[float, float], end: tuple[float, float],
                          thickness: int) -> None:
        """Draw a smooth anti-aliased line with given thickness."""
        if thickness == 1:
            pygame.draw.aaline(self.screen, color, start, end)
        else:
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            length = math.sqrt(dx * dx + dy * dy)
            if length == 0:
                return
            perp_x = -dy / length
            perp_y = dx / length
            offset_step = 0.5
            for i in range(thickness):
                offset = (i - (thickness - 1) / 2) * offset_step
                s = (start[0] + perp_x * offset, start[1] + perp_y * offset)
                e = (end[0] + perp_x * offset, end[1] + perp_y * offset)
                pygame.draw.aaline(self.screen, color, s, e)

    def _handle_results_event(self, event: pygame.event.Event) -> None:
        """Handle events on the results screen."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            btn_rect = pygame.Rect(SCREEN_WIDTH - 170, 10, 150, 40)
            if btn_rect.collidepoint(event.pos):
                self._trigger_transition('side_select', 0.3)

    # ═══════════════════════════════════════════════════════════════════
    # Utilities
    # ═══════════════════════════════════════════════════════════════════

    def _get_hero_icon(self, ename: int, size: int) -> pygame.Surface:
        """Load and cache a hero icon, resized to the given size."""
        cache_key = (ename, size)
        if cache_key not in self.hero_icons:
            path = os.path.join(ICON_DIR, f'{ename}.jpg')
            if os.path.exists(path):
                try:
                    img = pygame.image.load(path).convert()
                    img = pygame.transform.smoothscale(img, (size, size))
                    self.hero_icons[cache_key] = img
                except pygame.error:
                    self.hero_icons[cache_key] = self._fallback_icon(ename, size)
            else:
                self.hero_icons[cache_key] = self._fallback_icon(ename, size)
        return self.hero_icons[cache_key]

    def _fallback_icon(self, ename: int, size: int) -> pygame.Surface:
        """Create a colored rectangle as fallback when icon is missing."""
        node = None
        for current_node in self.graph.get_all_nodes().values():
            if current_node.ename == ename:
                node = current_node
                break

        if node and node.roles:
            color = ROLE_COLORS.get(node.roles[0], TEXT_SECONDARY)
        else:
            color = TEXT_SECONDARY

        surface = pygame.Surface((size, size))
        surface.fill(color)
        return surface


if __name__ == '__main__':
    import python_ta

    python_ta.check_all(config={
        'max-line-length': 100,
        'extra-imports': ['os', 'time', 'math', 'random', 'pygame',
                          'graph', 'draft_engine'],
        'allowed-io': [],
        'disable': [
            'no-member',
            'too-many-lines',
            'too-many-instance-attributes',
            'protected-access'
        ]
    })
