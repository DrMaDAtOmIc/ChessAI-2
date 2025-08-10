import pygame
import chess
import chess.engine
import chess.pgn
import time
import sys
import os
import math
import io

# Updated dimensions
WIDTH, HEIGHT = 1200, 800  # Increased window size
BOARD_SIZE = 640  # Larger board size
SQUARE_SIZE = BOARD_SIZE // 8
BOARD_OFFSET_X = (WIDTH - BOARD_SIZE) // 2  # Center the board horizontally
MOVE_LIST_HEIGHT = 500  # Increased height for move list
MOVE_LIST_ITEM_HEIGHT = 24  # Slightly larger move list items

FPS = 60

# Colors
WHITE = (240, 217, 181)
BLACK = (181, 136, 99)
BG_COLOR = (36, 41, 46)
GREEN = (0, 255, 0)
RED = (255, 0, 0)
GREY = (200, 200, 200)
DARK_GREY = (128, 128, 128)
BLUE = (50, 100, 200)
DOT_COLOR = (0, 0, 0)
PROMOTION_BG = (70, 70, 70)
ARROW_COLORS = {
    'good': (0, 200, 0, 150),
    'bad': (200, 0, 0, 150),
    'best': (0, 100, 255, 150)
}

DIFFICULTY_MAP = {
    "Beginner": 1,
    "Intermediate": 10,
    "Advanced": 20
}

TIME_CONTROLS = {
    "3+2": (3 * 60, 2),
    "15+10": (15 * 60, 10),
    "1h30m+30s": (90 * 60, 30)
}

pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("VCS_Portal_Chess")
clock = pygame.time.Clock()
font = pygame.font.SysFont("arial", 18)  # Slightly larger font
big_font = pygame.font.SysFont("arial", 24, bold=True)
tiny_font = pygame.font.SysFont("arial", 16)
result_font = pygame.font.SysFont("arial", 28, bold=True)

# Load images
IMAGES = {}
SMALL_IMAGES = {}  # For captured pieces display
for color in ["w", "b"]:
    for piece in ["P", "R", "N", "B", "Q", "K"]:
        path = f"images/{color}{piece}.png"
        if not os.path.exists(path):
            # If image missing, create a colored rect as fallback
            surf = pygame.Surface((SQUARE_SIZE, SQUARE_SIZE))
            surf.fill(GREY)
            IMAGES[f"{color}{piece}"] = pygame.transform.scale(surf, (SQUARE_SIZE, SQUARE_SIZE))
            SMALL_IMAGES[f"{color}{piece}"] = pygame.transform.scale(surf, (SQUARE_SIZE//2, SQUARE_SIZE//2))
        else:
            img = pygame.image.load(path).convert_alpha()
            IMAGES[f"{color}{piece}"] = pygame.transform.scale(img, (SQUARE_SIZE, SQUARE_SIZE))
            SMALL_IMAGES[f"{color}{piece}"] = pygame.transform.scale(img, (SQUARE_SIZE//2, SQUARE_SIZE//2))

# Utility: map piece type to letter and value
PIECE_LETTER = {
    chess.PAWN: "P",
    chess.KNIGHT: "N",
    chess.BISHOP: "B",
    chess.ROOK: "R",
    chess.QUEEN: "Q",
    chess.KING: "K"
}
PIECE_VALUE = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0
}


class GameState:
    def __init__(self, player_color, difficulty, base_time, increment):
        self.board = chess.Board()
        self.selected_square = None
        self.player_color = player_color
        self.difficulty = difficulty
        self.base_time = base_time
        self.increment = increment
        self.move_history = []
        self.timers = {
            chess.WHITE: base_time,
            chess.BLACK: base_time
        }
        self.last_move_time = time.time()
        self.turn = chess.WHITE
        engine_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stockfish.exe")
        if not os.path.exists(engine_path):
            engine_path = "stockfish"
        self.engine = chess.engine.SimpleEngine.popen_uci(engine_path)
        self.game_over = False
        self.premove = None
        self.engine_thinking = False
        self.engine_think_start = None
        self.pending_engine_move = None
        self.result_added = False
        self.captured = {
            chess.WHITE: [],
            chess.BLACK: []
        }
        self.promotion_pending = None
        self.last_settings = None
        self.material_diff = 0
        self.analysis_mode = False
        self.analysis_arrows = []
        self.current_move_index = 0
        self.move_list_scroll = 0
        self.max_scroll = 0

    def get_engine_move(self):
        skill = DIFFICULTY_MAP.get(self.difficulty, 10)
        try:
            self.engine.configure({"Skill Level": skill})
        except Exception:
            pass
        think_time = 0.5 if skill <= 5 else 1.0 if skill <= 15 else 2.0
        try:
            result = self.engine.play(self.board, chess.engine.Limit(time=think_time))
            return result.move
        except Exception:
            return None

    def _record_capture_if_any(self, board_before, move):
        captured_piece = None
        captured_color = None
        if board_before.is_capture(move):
            if board_before.is_en_passant(move):
                captured_sq = move.to_square - 8 if board_before.turn == chess.WHITE else move.to_square + 8
                captured_piece = board_before.piece_at(captured_sq)
            else:
                captured_piece = board_before.piece_at(move.to_square)
        if captured_piece:
            captured_color = captured_piece.color
            capturer = not captured_color
            letter = PIECE_LETTER.get(captured_piece.piece_type, "?")
            self.captured[capturer].append(letter)
            piece_value = PIECE_VALUE.get(captured_piece.piece_type, 0)
            self.material_diff += piece_value if capturer == chess.WHITE else -piece_value

    def make_move(self, move):
        if move in self.board.legal_moves:
            board_before = self.board.copy()
            self._record_capture_if_any(board_before, move)
            self.board.push(move)
            self.move_history.append(move)
            self.turn = not self.turn
            self.last_move_time = time.time()
            self.timers[not self.turn] += self.increment
            self.move_list_scroll = self.max_scroll
            return True
        return False

    def update_timer(self):
        now = time.time()
        elapsed = now - self.last_move_time
        self.timers[self.turn] -= elapsed
        self.last_move_time = now
        if self.timers[self.turn] <= 0:
            self.game_over = True

    def draw_timers(self):
        for color in [chess.BLACK, chess.WHITE]:
            y = 10 if color == chess.BLACK else HEIGHT - 50
            timer_text = self.format_time(self.timers[color])
            label = "You" if color == self.player_color else f"{self.difficulty}"
            text = big_font.render(f"{label}: {timer_text}", True, (255, 255, 255))
            screen.blit(text, (BOARD_OFFSET_X + BOARD_SIZE + 30, y))

    def format_time(self, t):
        t = max(0, int(t))
        mins, secs = divmod(t, 60)
        return f"{mins}:{secs:02}"

    def draw_move_list(self):
        mid_x = BOARD_OFFSET_X + BOARD_SIZE + 30
        list_height = MOVE_LIST_HEIGHT
        pygame.draw.rect(screen, DARK_GREY, (mid_x, 100, WIDTH - mid_x - 30, list_height))
        
        move_list_surface = pygame.Surface((WIDTH - mid_x - 30, list_height))
        move_list_surface.fill(DARK_GREY)
        
        y = 0
        visible_items = list_height // MOVE_LIST_ITEM_HEIGHT
        
        total_moves = len(self.move_history) // 2 + (1 if len(self.move_history) % 2 else 0)
        self.max_scroll = max(0, total_moves - visible_items + 1)
        self.move_list_scroll = min(self.move_list_scroll, self.max_scroll)
        
        start_idx = self.move_list_scroll * 2
        end_idx = min(len(self.move_history), start_idx + visible_items * 2)
        
        for i in range(start_idx, end_idx, 2):
            mn = i // 2 + 1
            left = self.move_history[i]
            right = self.move_history[i+1] if i+1 < len(self.move_history) else None

            left_text = self._move_to_string(left)
            line = f"{mn}. {left_text}"
            if right is not None:
                right_text = self._move_to_string(right)
                line = f"{line}    {right_text}"
            text = font.render(line, True, (0, 0, 0))
            move_list_surface.blit(text, (10, y))
            y += MOVE_LIST_ITEM_HEIGHT

        if self.max_scroll > 0:
            scrollbar_height = list_height * visible_items / (visible_items + self.max_scroll)
            scrollbar_pos = (list_height - scrollbar_height) * (self.move_list_scroll / self.max_scroll)
            pygame.draw.rect(move_list_surface, (100, 100, 100), 
                            (WIDTH - mid_x - 40, scrollbar_pos, 10, scrollbar_height))
        
        screen.blit(move_list_surface, (mid_x, 100))

    def _move_to_string(self, mv):
        if isinstance(mv, str):
            return mv
        elif isinstance(mv, chess.Move):
            try:
                temp_board = chess.Board()
                for m in self.move_history[:self.move_history.index(mv)]:
                    if isinstance(m, chess.Move):
                        temp_board.push(m)
                san = temp_board.san(mv)
                return san
            except Exception:
                return mv.uci()
        else:
            return str(mv)

    def resign(self, resigning_color):
        if self.game_over:
            return
        if resigning_color == chess.WHITE:
            msg = "0-1  GAME OVER! BLACK IS VICTORIOUS (WHITE RESIGNED)!"
        else:
            msg = "1-0  GAME OVER! WHITE IS VICTORIOUS (BLACK RESIGNED)!"
        self.move_history.append(msg)
        self.game_over = True
        self.result_added = True

    def enter_analysis_mode(self):
        self.analysis_mode = True
        self.current_move_index = len(self.move_history)
        self.analyze_position()

    def exit_analysis_mode(self):
        self.analysis_mode = False
        self.analysis_arrows = []
        temp_board = chess.Board()
        for move in self.move_history:
            if isinstance(move, chess.Move):
                temp_board.push(move)
        self.board = temp_board

    def analyze_position(self):
        if not self.analysis_mode:
            return
        
        temp_board = chess.Board()
        for move in self.move_history[:self.current_move_index]:
            if isinstance(move, chess.Move):
                temp_board.push(move)
        
        try:
            info = self.engine.analyse(temp_board, chess.engine.Limit(time=0.5))
            self.analysis_arrows = []
            
            if 'pv' in info and len(info['pv']) > 0:
                best_move = info['pv'][0]
                from_sq = best_move.from_square
                to_sq = best_move.to_square
                self.analysis_arrows.append(('best', from_sq, to_sq))
            
            if 'multipv' in info:
                for multipv in info['multipv']:
                    if multipv.get('pv') and len(multipv['pv']) > 0:
                        move = multipv['pv'][0]
                        from_sq = move.from_square
                        to_sq = move.to_square
                        score = multipv.get('score', chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE))
                        relative_score = score.white().score()
                        if relative_score is not None and abs(relative_score) > 100:
                            arrow_type = 'good' if relative_score > 0 else 'bad'
                            self.analysis_arrows.append((arrow_type, from_sq, to_sq))
        except Exception as e:
            print(f"Analysis error: {e}")

    def navigate_analysis(self, direction):
        if not self.analysis_mode:
            return
        
        if direction == 'forward' and self.current_move_index < len(self.move_history):
            move = self.move_history[self.current_move_index]
            if isinstance(move, chess.Move):
                self.board.push(move)
                self.current_move_index += 1
        elif direction == 'backward' and self.current_move_index > 0:
            self.board.pop()
            self.current_move_index -= 1
        
        self.analyze_position()


def draw_board():
    colors = [WHITE, BLACK]
    for r in range(8):
        for c in range(8):
            color = colors[(r + c) % 2]
            pygame.draw.rect(screen, color, pygame.Rect(BOARD_OFFSET_X + c*SQUARE_SIZE, r*SQUARE_SIZE, SQUARE_SIZE, SQUARE_SIZE))


def draw_pieces(board):
    for square in chess.SQUARES:
        piece = board.piece_at(square)
        if piece:
            col = chess.square_file(square)
            row = 7 - chess.square_rank(square)
            color_char = 'w' if piece.color == chess.WHITE else 'b'
            key = color_char + piece.symbol().upper()
            screen.blit(IMAGES[key], pygame.Rect(BOARD_OFFSET_X + col*SQUARE_SIZE, row*SQUARE_SIZE, SQUARE_SIZE, SQUARE_SIZE))


def draw_arrows(game):
    if not game.analysis_mode or not game.analysis_arrows:
        return
    
    for arrow in game.analysis_arrows:
        arrow_type, from_sq, to_sq = arrow
        color = ARROW_COLORS.get(arrow_type, (0, 0, 255, 150))
        
        from_col = chess.square_file(from_sq)
        from_row = 7 - chess.square_rank(from_sq)
        from_x = BOARD_OFFSET_X + from_col * SQUARE_SIZE + SQUARE_SIZE // 2
        from_y = from_row * SQUARE_SIZE + SQUARE_SIZE // 2
        
        to_col = chess.square_file(to_sq)
        to_row = 7 - chess.square_rank(to_sq)
        to_x = BOARD_OFFSET_X + to_col * SQUARE_SIZE + SQUARE_SIZE // 2
        to_y = to_row * SQUARE_SIZE + SQUARE_SIZE // 2
        
        pygame.draw.line(screen, color, (from_x, from_y), (to_x, to_y), 3)
        
        angle = math.atan2(to_y - from_y, to_x - from_x)
        arrow_size = 10
        arrow_points = [
            (to_x, to_y),
            (to_x - arrow_size * math.cos(angle + math.pi/6), to_y - arrow_size * math.sin(angle + math.pi/6)),
            (to_x - arrow_size * math.cos(angle - math.pi/6), to_y - arrow_size * math.sin(angle - math.pi/6))
        ]
        pygame.draw.polygon(screen, color, arrow_points)


def get_square_under_mouse():
    x, y = pygame.mouse.get_pos()
    x -= BOARD_OFFSET_X
    if x < 0 or x >= BOARD_SIZE or y >= BOARD_SIZE:
        return None
    col = x // SQUARE_SIZE
    row = 7 - (y // SQUARE_SIZE)
    return chess.square(col, row)


def draw_dotted_moves(game, selected_square):
    if selected_square is None:
        return
    piece = game.board.piece_at(selected_square)
    if piece is None or piece.color != game.turn:
        return
    legal_moves = [move for move in game.board.legal_moves if move.from_square == selected_square]
    for move in legal_moves:
        to_sq = move.to_square
        col = chess.square_file(to_sq)
        row = 7 - chess.square_rank(to_sq)
        center_x = BOARD_OFFSET_X + col * SQUARE_SIZE + SQUARE_SIZE // 2
        center_y = row * SQUARE_SIZE + SQUARE_SIZE // 2
        radius = 10
        draw_dotted_circle(screen, DOT_COLOR, (center_x, center_y), radius, 6)


def draw_dotted_circle(surface, color, center, radius, dots_count):
    for i in range(dots_count):
        angle = 2 * math.pi * i / dots_count
        x = int(center[0] + radius * math.cos(angle))
        y = int(center[1] + radius * math.sin(angle))
        pygame.draw.circle(surface, color, (x, y), 3)


def draw_start_screen(selected_color, selected_difficulty, selected_time_control):
    screen.fill(BG_COLOR)
    title = big_font.render("Play vs AI", True, (255, 255, 255))
    screen.blit(title, (WIDTH//2 - title.get_width()//2, 30))

    # color buttons
    white_btn_color = GREEN if selected_color == chess.WHITE else GREY
    black_btn_color = GREEN if selected_color == chess.BLACK else GREY
    pygame.draw.rect(screen, white_btn_color, (WIDTH//2 - 220, 100, 160, 60))
    pygame.draw.rect(screen, black_btn_color, (WIDTH//2 + 60, 100, 160, 60))
    screen.blit(big_font.render("Play as White", True, (0, 0, 0)), (WIDTH//2 - 200, 120))
    screen.blit(big_font.render("Play as Black", True, (0, 0, 0)), (WIDTH//2 + 80, 120))

    # difficulty
    for i, level in enumerate(["Beginner", "Intermediate", "Advanced"]):
        x = WIDTH//2 - 300 + i*200
        color = GREEN if selected_difficulty == level else GREY
        pygame.draw.rect(screen, color, (x, 200, 160, 50))
        screen.blit(big_font.render(level, True, (0, 0, 0)), (x + 10, 210))

    # time controls
    for i, tc in enumerate(list(TIME_CONTROLS.keys())):
        x = WIDTH//2 - 300 + i*200
        color = GREEN if selected_time_control == tc else GREY
        pygame.draw.rect(screen, color, (x, 280, 160, 50))
        screen.blit(big_font.render(tc, True, (0, 0, 0)), (x + 10, 290))

    # start
    if selected_color is not None and selected_difficulty is not None and selected_time_control is not None:
        pygame.draw.rect(screen, RED, (WIDTH//2 - 80, 380, 160, 60))
        start_text = big_font.render("START", True, (255, 255, 255))
        screen.blit(start_text, (WIDTH//2 - start_text.get_width()//2, 400))

    # Exit button
    pygame.draw.rect(screen, (200, 0, 0), (20, HEIGHT - 70, 120, 50))
    exit_text = big_font.render("EXIT", True, (255, 255, 255))
    screen.blit(exit_text, (20 + (120 - exit_text.get_width()) // 2, HEIGHT - 55))


def start_screen():
    selected_color = None
    selected_difficulty = None
    selected_time_control = None
    
    while True:
        draw_start_screen(selected_color, selected_difficulty, selected_time_control)
        pygame.display.flip()
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            
            elif event.type == pygame.MOUSEBUTTONDOWN:
                pos = pygame.mouse.get_pos()
                
                # Check color selection
                if WIDTH//2 - 220 <= pos[0] <= WIDTH//2 - 60 and 100 <= pos[1] <= 160:
                    selected_color = chess.WHITE
                elif WIDTH//2 + 60 <= pos[0] <= WIDTH//2 + 220 and 100 <= pos[1] <= 160:
                    selected_color = chess.BLACK
                
                # Check difficulty selection
                for i, level in enumerate(["Beginner", "Intermediate", "Advanced"]):
                    x = WIDTH//2 - 300 + i*200
                    if x <= pos[0] <= x + 160 and 200 <= pos[1] <= 250:
                        selected_difficulty = level
                
                # Check time control selection
                for i, tc in enumerate(list(TIME_CONTROLS.keys())):
                    x = WIDTH//2 - 300 + i*200
                    if x <= pos[0] <= x + 160 and 280 <= pos[1] <= 330:
                        selected_time_control = tc
                
                # Check start button
                if (selected_color is not None and selected_difficulty is not None and selected_time_control is not None and
                    WIDTH//2 - 80 <= pos[0] <= WIDTH//2 + 80 and 380 <= pos[1] <= 440):
                    return selected_color, selected_difficulty, selected_time_control
                
                # Check exit button
                if 20 <= pos[0] <= 140 and HEIGHT - 70 <= pos[1] <= HEIGHT - 20:
                    pygame.quit()
                    sys.exit()


def check_game_result(game):
    if game.result_added:
        return

    if game.board.is_game_over(claim_draw=False) or game.game_over:
        if game.board.is_checkmate():
            res = game.board.result()
            if res == "1-0":
                msg = "1-0  GAME OVER! WHITE IS VICTORIOUS!"
            elif res == "0-1":
                msg = "0-1  GAME OVER! BLACK IS VICTORIOUS!"
            else:
                msg = "GAME OVER! CHECKMATE!"
        elif game.board.is_stalemate():
            msg = "1/2-1/2  GAME OVER! STALEMATE!"
        elif game.board.is_fifty_moves():
            msg = "1/2-1/2  GAME OVER! BY 50 MOVE RULE!"
        elif game.board.is_repetition(3):
            msg = "1/2-1/2  GAME OVER! BY THREEFOLD REPETITION!"
        elif game.board.is_insufficient_material():
            msg = "1/2-1/2  GAME OVER! DRAW BY INSUFFICIENT MATERIAL!"
        elif game.game_over:
            if game.timers[chess.WHITE] <= 0:
                msg = "0-1  GAME OVER! BLACK IS VICTORIOUS (WHITE FLAGGED)!"
            elif game.timers[chess.BLACK] <= 0:
                msg = "1-0  GAME OVER! WHITE IS VICTORIOUS (BLACK FLAGGED)!"
            else:
                msg = "GAME OVER!"
        else:
            msg = "GAME OVER!"

        game.move_history.append(msg)
        game.result_added = True


def draw_captured_info(game):
    left_x = BOARD_OFFSET_X + BOARD_SIZE + 30
    
    # White captured pieces (black pieces)
    for i, piece in enumerate(game.captured[chess.WHITE]):
        piece_key = 'b' + piece
        if piece_key in SMALL_IMAGES:
            screen.blit(SMALL_IMAGES[piece_key], (left_x + i * 20, 40))
    
    # Black captured pieces (white pieces)
    for i, piece in enumerate(game.captured[chess.BLACK]):
        piece_key = 'w' + piece
        if piece_key in SMALL_IMAGES:
            screen.blit(SMALL_IMAGES[piece_key], (left_x + i * 20, 80))
    
    # Material difference bar
    max_diff = 39
    diff = game.material_diff
    clamped_diff = max(-max_diff, min(max_diff, diff))
    bar_width = 220
    white_width = bar_width * (0.5 + 0.5 * clamped_diff / max_diff)
    
    pygame.draw.rect(screen, DARK_GREY, (left_x, 60, bar_width, 10))
    pygame.draw.rect(screen, WHITE, (left_x, 60, white_width, 10))
    pygame.draw.rect(screen, BLACK, (left_x + white_width, 60, bar_width - white_width, 10))
    
    abs_diff = abs(diff)
    adv_text = f"{'+' if diff > 0 else '-' if diff < 0 else ''}{abs_diff}"
    adv_surface = tiny_font.render(adv_text, True, (255, 255, 255))
    screen.blit(adv_surface, (left_x + bar_width//2 - adv_surface.get_width()//2, 60 - 20))


def draw_promotion_dialog(game):
    if not game.promotion_pending:
        return
    
    color = game.promotion_pending['color']
    to_sq = game.promotion_pending['to']
    col = chess.square_file(to_sq)
    row = chess.square_rank(to_sq)
    
    is_white = color == chess.WHITE
    x = BOARD_OFFSET_X + col * SQUARE_SIZE
    y = (7 - row) * SQUARE_SIZE if is_white else (7 - row - 3) * SQUARE_SIZE
    
    pygame.draw.rect(screen, PROMOTION_BG, (x, y, SQUARE_SIZE, SQUARE_SIZE * 4))
    
    pieces = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT] if is_white else [chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN]
    
    for i, piece_type in enumerate(pieces):
        piece_y = y + i * SQUARE_SIZE
        pygame.draw.rect(screen, GREY if i % 2 == 0 else WHITE, (x, piece_y, SQUARE_SIZE, SQUARE_SIZE))
        piece_char = PIECE_LETTER[piece_type]
        key = ('w' if color == chess.WHITE else 'b') + piece_char
        screen.blit(IMAGES[key], (x, piece_y))


def handle_promotion_click(game, mouse_pos):
    if not game.promotion_pending:
        return False
    
    color = game.promotion_pending['color']
    to_sq = game.promotion_pending['to']
    col = chess.square_file(to_sq)
    row = chess.square_rank(to_sq)
    
    is_white = color == chess.WHITE
    x = BOARD_OFFSET_X + col * SQUARE_SIZE
    y_start = (7 - row) * SQUARE_SIZE if is_white else (7 - row - 3) * SQUARE_SIZE
    
    mx, my = mouse_pos
    if not (x <= mx <= x + SQUARE_SIZE and y_start <= my <= y_start + SQUARE_SIZE * 4):
        return False
    
    rel_y = my - y_start
    piece_index = rel_y // SQUARE_SIZE
    pieces = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT] if is_white else [chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN]
    
    if 0 <= piece_index < 4:
        promo_move = chess.Move(game.promotion_pending['from'], to_sq, promotion=pieces[piece_index])
        if game.make_move(promo_move):
            game.promotion_pending = None
            return True
    
    game.promotion_pending = None
    return False


def draw_ui(game):
    screen.fill(BG_COLOR)
    draw_board()
    draw_pieces(game.board)
    game.draw_timers()
    draw_captured_info(game)

    check_game_result(game)

    game.draw_move_list()
    draw_dotted_moves(game, game.selected_square)
    draw_arrows(game)

    if game.promotion_pending:
        draw_promotion_dialog(game)

    # Game over buttons moved to bottom
    if game.game_over or game.board.is_game_over():
        result_msg = ""
        if game.move_history:
            last_item = game.move_history[-1]
            if isinstance(last_item, str):
                result_msg = last_item.split("  ")[0]
        
        if result_msg:
            text = result_font.render(result_msg, True, (255, 255, 255))
            screen.blit(text, (WIDTH // 2 - text.get_width() // 2, HEIGHT // 2 - 40))

        # Buttons at bottom of screen
        button_width = 120
        button_spacing = 20
        total_width = 3 * button_width + 2 * button_spacing
        start_x = WIDTH // 2 - total_width // 2
        button_y = HEIGHT - 80  # Position at bottom
        
        pygame.draw.rect(screen, GREEN, (start_x, button_y, button_width, 50))
        rematch_text = big_font.render("Rematch", True, (0, 0, 0))
        screen.blit(rematch_text, (start_x + (button_width - rematch_text.get_width())//2, button_y + 15))

        pygame.draw.rect(screen, GREY, (start_x + button_width + button_spacing, button_y, button_width, 50))
        restart_text = big_font.render("Restart", True, (0, 0, 0))
        screen.blit(restart_text, (start_x + button_width + button_spacing + (button_width - restart_text.get_width())//2, button_y + 15))

        pygame.draw.rect(screen, BLUE, (start_x + 2*(button_width + button_spacing), button_y, button_width, 50))
        analysis_text = big_font.render("Analyze", True, (0, 0, 0))
        screen.blit(analysis_text, (start_x + 2*(button_width + button_spacing) + (button_width - analysis_text.get_width())//2, button_y + 15))
    else:
        # Resign button at bottom right
        pygame.draw.rect(screen, RED, (WIDTH - 140, HEIGHT - 60, 120, 50))
        screen.blit(big_font.render("Resign", True, (255, 255, 255)), (WIDTH - 130, HEIGHT - 45))

        # difficulty quick-switch at bottom left
        for i, level in enumerate(["Beginner", "Intermediate", "Advanced"]):
            x = 20 + i*150
            color = GREEN if game.difficulty == level else DARK_GREY
            pygame.draw.rect(screen, color, (x, HEIGHT - 60, 140, 50))
            screen.blit(font.render(level, True, (0, 0, 0)), (x + 10, HEIGHT - 45))
    
    # Analysis mode controls at bottom center
    if game.analysis_mode:
        control_width = 80
        control_spacing = 10
        total_width = 3 * control_width + 2 * control_spacing
        start_x = WIDTH // 2 - total_width // 2
        control_y = HEIGHT - 60
        
        pygame.draw.rect(screen, GREY, (start_x, control_y, control_width, 50))
        screen.blit(big_font.render("<<", True, (0, 0, 0)), (start_x + 25, control_y + 15))
        
        pygame.draw.rect(screen, GREY, (start_x + control_width + control_spacing, control_y, control_width, 50))
        screen.blit(big_font.render(">>", True, (0, 0, 0)), (start_x + control_width + control_spacing + 25, control_y + 15))
        
        pygame.draw.rect(screen, RED, (start_x + 2*(control_width + control_spacing), control_y, control_width, 50))
        screen.blit(big_font.render("Exit", True, (255, 255, 255)), (start_x + 2*(control_width + control_spacing) + 20, control_y + 15))


def main():
    last_settings = None
    rematch_requested = False

    while True:
        if not rematch_requested:
            player_color, difficulty, time_control = start_screen()
            last_settings = (player_color, difficulty, time_control)
        else:
            player_color, difficulty, time_control = last_settings
            rematch_requested = False

        base_time, increment = TIME_CONTROLS[time_control]
        game = GameState(player_color, difficulty, base_time, increment)
        game.last_settings = last_settings

        running = True
        while running:
            clock.tick(FPS)

            if not game.game_over and not game.board.is_game_over():
                game.update_timer()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    game.engine.quit()
                    pygame.quit()
                    sys.exit()

                elif event.type == pygame.MOUSEBUTTONDOWN:
                    pos = pygame.mouse.get_pos()

                    if game.promotion_pending:
                        used = handle_promotion_click(game, pos)
                        if used:
                            continue

                    if (game.game_over or game.board.is_game_over()):
                        button_width = 120
                        button_spacing = 20
                        total_width = 3 * button_width + 2 * button_spacing
                        start_x = WIDTH // 2 - total_width // 2
                        button_y = HEIGHT - 80
                        
                        # rematch button
                        if start_x <= pos[0] <= start_x + button_width and button_y <= pos[1] <= button_y + 50:
                            rematch_requested = True
                            running = False
                            try:
                                game.engine.quit()
                            except Exception:
                                pass
                            break
                        # restart button
                        elif start_x + button_width + button_spacing <= pos[0] <= start_x + 2*button_width + button_spacing and button_y <= pos[1] <= button_y + 50:
                            running = False
                            try:
                                game.engine.quit()
                            except Exception:
                                pass
                            break
                        # analysis button
                        elif start_x + 2*(button_width + button_spacing) <= pos[0] <= start_x + 3*button_width + 2*button_spacing and button_y <= pos[1] <= button_y + 50:
                            game.enter_analysis_mode()
                            continue

                    if not (game.game_over or game.board.is_game_over()):
                        # Resign button
                        if WIDTH - 140 <= pos[0] <= WIDTH - 20 and HEIGHT - 60 <= pos[1] <= HEIGHT - 10:
                            resigning_color = game.player_color
                            game.resign(resigning_color)
                            continue

                        # difficulty switches
                        for i, level in enumerate(["Beginner", "Intermediate", "Advanced"]):
                            x = 20 + i*150
                            if x <= pos[0] <= x + 140 and HEIGHT - 60 <= pos[1] <= HEIGHT - 10:
                                game.difficulty = level

                        # Board click
                        square = get_square_under_mouse()
                        if square is not None:
                            if game.selected_square is None:
                                piece = game.board.piece_at(square)
                                if piece and piece.color == game.player_color and game.turn == game.player_color:
                                    game.selected_square = square
                            else:
                                tentative_move = chess.Move(game.selected_square, square)
                                piece = game.board.piece_at(game.selected_square)
                                is_pawn_promotion = False
                                if piece and piece.piece_type == chess.PAWN:
                                    to_rank = chess.square_rank(square)
                                    if (piece.color == chess.WHITE and to_rank == 7) or (piece.color == chess.BLACK and to_rank == 0):
                                        for promo in [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]:
                                            mv = chess.Move(game.selected_square, square, promotion=promo)
                                            if mv in game.board.legal_moves:
                                                is_pawn_promotion = True
                                                break
                                if is_pawn_promotion:
                                    game.promotion_pending = {'from': game.selected_square, 'to': square, 'color': piece.color}
                                else:
                                    move = chess.Move(game.selected_square, square)
                                    if move in game.board.legal_moves:
                                        made = game.make_move(move)
                                        if made:
                                            if not game.board.is_game_over() and not game.game_over:
                                                game.engine_thinking = True
                                                game.engine_think_start = time.time()
                                                game.pending_engine_move = None
                                        game.selected_square = None
                                    else:
                                        game.selected_square = None

                    if game.analysis_mode:
                        control_width = 80
                        control_spacing = 10
                        total_width = 3 * control_width + 2 * control_spacing
                        start_x = WIDTH // 2 - total_width // 2
                        control_y = HEIGHT - 60
                        
                        if start_x <= pos[0] <= start_x + control_width and control_y <= pos[1] <= control_y + 50:
                            game.navigate_analysis('backward')
                        elif start_x + control_width + control_spacing <= pos[0] <= start_x + 2*control_width + control_spacing and control_y <= pos[1] <= control_y + 50:
                            game.navigate_analysis('forward')
                        elif start_x + 2*(control_width + control_spacing) <= pos[0] <= start_x + 3*control_width + 2*control_spacing and control_y <= pos[1] <= control_y + 50:
                            game.exit_analysis_mode()

                elif event.type == pygame.MOUSEWHEEL:
                    if not game.analysis_mode:
                        game.move_list_scroll = max(0, min(game.move_list_scroll - event.y, game.max_scroll))

            if not (game.game_over or game.board.is_game_over()) and game.engine_thinking:
                if time.time() - game.engine_think_start >= 0.3:
                    if game.pending_engine_move is None:
                        game.pending_engine_move = game.get_engine_move()
                    if game.pending_engine_move:
                        game.make_move(game.pending_engine_move)
                    game.engine_thinking = False
                    game.pending_engine_move = None

            if not game.result_added and (game.board.is_repetition(3) or game.board.can_claim_threefold_repetition()):
                game.move_history.append("1/2-1/2  GAME OVER! BY THREEFOLD REPETITION!")
                game.result_added = True
                game.game_over = True
            if not game.result_added and game.board.is_fifty_moves():
                game.move_history.append("1/2-1/2  GAME OVER! BY 50 MOVE RULE!")
                game.result_added = True
                game.game_over = True

            draw_ui(game)
            pygame.display.flip()

        try:
            game.engine.quit()
        except Exception:
            pass


if __name__ == "__main__":
    main()