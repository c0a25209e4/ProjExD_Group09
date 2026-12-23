from enum import Enum, auto
import os
import math
import random
import time
import sys

import pygame as pg
os.chdir(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(os.path.dirname(__file__), "assets")  # 画像フォルダの場所
WIDTH, HEIGHT = 960, 540  # ゲーム画面の横幅と高さ（px）
PLAYER_BOTTOM = (WIDTH * 4 // 5, HEIGHT)  # 主人公の足元を画面右下に固定する
SPEED = 100  # 1秒あたりの移動距離（px）
LAST_DAY = 5  # ゲーム終了までの日数
SCENES = [  # 場面名と画像ファイル名を、通る順番に並べる
    ("学校前", "01.png"),
    ("商店街", "02.png"),
    ("アパート", "03.png"),
    ("自宅前", "04.png"),
]


class Route:
    """複数の背景画像を横につなげ、一続きの帰り道を管理するクラス。

    images: 読み込んだ背景画像のリスト。
    edges: 道の右端から測った各背景の終端位置。
    limit: 最後の背景の左端までのスクロール可能距離（px）。
    """

    def __init__(self):
        """背景画像を読み込み、各背景の境界と移動可能距離を計算する。"""
        self.images = [load_image(file, HEIGHT).convert() for _, file in SCENES]  # 背景の高さを画面に合わせる
        self.edges = []  # 各背景の終端位置を保存するリスト
        total = 0  # 全背景の横幅の合計
        for image in self.images:
            total += image.get_width()  # 画像の横幅を順番に足す
            self.edges.append(total)  # 例：幅1000pxずつなら [1000, 2000, ...]
        self.limit = total - WIDTH  # 最後の背景を画面に収めるまでの移動可能距離

    def scene_at(self, distance):
        """主人公の背後にある背景の番号を返す。

        Args:
            distance: 道のスタート地点からの移動距離（px）。
        Returns:
            現在の背景番号（0から始まる整数）。
        """
        position = round(distance) + WIDTH - PLAYER_BOTTOM[0]  # 道の右端から主人公までの距離
        for index, edge in enumerate(self.edges):  # 背景番号と終端位置を順番に取り出す
            if position <= edge:  # 主人公がこの背景の終端を越えていない場合
                return index
        return len(self.images) - 1  # 最後の背景の番号を返す

    def draw(self, screen, distance):
        """移動距離に応じて背景画像を画面に描画する。

        背景画像は右から左へ隙間なく並べる。
        主人公が左に進むほど、背景画像を右に移動させる。

        Args:
            screen: 描画先のPygame画面。
            distance: スタート地点からの移動距離（px）。
        """
        right = WIDTH + round(distance)  # 最初の背景の右端の座標
        for image in self.images:
            left = right - image.get_width()  # 右端から画像の横幅を引き、左端を求める
            if left < WIDTH and right > 0:  # 画面内に見えている画像だけを描画する
                screen.blit(image, (left, 0))  # 画像の左上を指定した位置に描く
            right = left  # 次の背景の右端を現在の背景の左端につなげる


class State(Enum):
    """現在表示している画面を区別するための列挙型。

    auto() によって各状態に異なる値を自動で割り当てる。
    """

    TITLE = auto()  # タイトル画面
    WALK = auto()  # 帰り道（プレイ中）
    END = auto()  # 終了画面


def load_image(filename, height):
    """assets フォルダから画像を読み込み、縦横比を保って拡大・縮小する。

    Args:
        filename: 読み込む画像のファイル名。
        height: 変更後の画像の高さ（px）。
    Returns:
        サイズを変更したPygameの画像（Surface）。
    """
    image = pg.image.load(os.path.join(ASSETS, filename)).convert_alpha()  # 透明部分も保持して読み込む
    width = round(image.get_width() * height / image.get_height())  # 元の縦横比を保つ横幅を計算する
    return pg.transform.smoothscale(image, (width, height))  # なめらかに拡大・縮小する


class Sound:
    """BGMと足音を管理するクラス。"""

    BGM = (  # SCENESと同じ順番
        "壊れた時計.mp3",  # 学校前
        "壊れた時計.mp3",  # 商店街
        "疑惑の霧.mp3",    # アパート
        "疑惑の霧.mp3",    # 自宅前
    )
    FOOTSTEP = "アスファルトの上を歩く1.mp3"

    def __init__(self):
        """足音を読み込み、再生状態を初期化する。"""
        self.footstep = pg.mixer.Sound(os.path.join(ASSETS, self.FOOTSTEP))
        self.bgm = None  # 再生中のBGMファイル名
        self.stepping = False  # 足音が鳴っているか

    def update(self, state, scene, left_pressed):
        """ゲームの状態に合わせてBGMと足音を切り替える。

        Args:
            state: 現在の画面状態（State）。
            scene: 現在の場面番号。
            left_pressed: 左キーが押されているかどうか。
        """
        walking = state == State.WALK
        self.update_bgm(self.BGM[scene] if walking else None)
        self.update_footstep(walking and left_pressed)

    def update_bgm(self, file):
        """曲が変わるときだけ切り替えてループ再生する。Noneなら停止する。"""
        if file == self.bgm:
            return
        if file is None:
            pg.mixer.music.stop()
        else:
            pg.mixer.music.load(os.path.join(ASSETS, file))
            pg.mixer.music.play(-1)  # 無限ループ
        self.bgm = file

    def update_footstep(self, stepping):
        """歩き始めで足音を再生し、止まったら停止する。
        
        Args:
            stepping 音を鳴らすべきか
        """
        # self.stepping 音が鳴っていたか
        # 歩く音が16秒の音楽なので足音が重ならない鳴らないようにする。
        if stepping == self.stepping:
            return
        if stepping:
            self.footstep.play(-1)
        else:
            self.footstep.stop()
        self.stepping = stepping


class Game:
    """ゲーム全体の進行と表示を管理するクラス。

    日数、現在の場面、移動距離、画面状態を保持する。
    キー入力を受け取り、ゲームの状態を更新して描画する。
    """

    def __init__(self):
        """必要な画像と背景を読み込み、ゲームを初期状態にする。"""
        self.title = load_image("title.png", HEIGHT)  # タイトル画像
        self.ending = load_image("end.png", HEIGHT)  # 終了画面の画像
        self.player = load_image("woman.png", 500)  # 主人公の画像（高さ500px）
        self.route = Route()  # 背景の管理を担当するRouteクラスのインスタンス
        self.day = 1  # 1日目から開始する
        self.scene = 0  # 最初の背景から開始する
        self.distance = 0.0  # スタート地点からの移動距離
        self.change_state(State.TITLE)  # 最初はタイトル画面を表示する
        self.walking = False # メソッド間で歩いてるか共有する。
        self.sound = Sound()  # BGMと足音の管理

    def change_state(self, state):
        """ゲームの画面状態を変更し、ウィンドウのタイトルを更新する。

        Args:
            state: 変更先のState（TITLE、WALK、END）。
        """
        self.state = state  # 新しい画面状態を保存する
        caption = "かえりみち"  # ウィンドウの基本タイトル
        if state == State.WALK:
            caption += f"  |  {self.day}日目  {SCENES[self.scene][0]}"  # プレイ中の日数と場面を表示する
        pg.display.set_caption(caption)

    def key_down(self, key):
        """キーを押した瞬間に実行する画面切り替え処理。

        タイトル画面のEnterで開始し、終了画面のEnterでタイトルへ戻る。

        Args:
            key: 押されたキーを表すPygameのキーコード。
        """
        if self.state == State.TITLE and key == pg.K_RETURN:
            self.change_state(State.WALK)  # タイトルからプレイ画面へ移動する
        elif self.state == State.END and key == pg.K_RETURN:
            self.day = 1  # 日数をリセットする
            self.scene = 0  # 背景番号をリセットする
            self.distance = 0.0  # 移動距離をリセットする
            self.change_state(State.TITLE)  # タイトル画面に戻る

    def update(self, seconds, left_pressed):
        """毎フレーム、移動距離・場面・日数・画面状態を更新する。

        Args:
            seconds: 前のフレームからの経過時間（秒）。
            left_pressed: 左キーが押されているかどうか（True/False）。
        """
        self.walking = self.state == State.WALK and left_pressed and seconds > 0

        if not self.walking:
            return  # プレイ中に左キーを押している場合だけ進む

        if self.distance >= self.route.limit:  # 道の終点に到達した場合
            if self.day >= LAST_DAY:  # 最終日かどうかを調べる
                self.change_state(State.END)  # 最終日なら終了画面に進む
                return
            self.day += 1  # 次の日へ進む
            self.distance = 0.0  # 道のスタート地点に戻る
            self.scene = 0  # 最初の背景に戻る
            self.change_state(State.WALK)  # プレイ画面を更新する
            return

        self.distance = min(self.route.limit, self.distance + SPEED * seconds)  # 速度×時間で移動し、終点を超えないようにする
        scene = self.route.scene_at(self.distance)  # 主人公の背後にある背景の番号を取得する
        if scene != self.scene:  # 別の背景に移動した場合
            self.scene = scene
            self.change_state(State.WALK)  # ウィンドウの場面名を更新する

    def draw(self, screen):
        """現在の画面状態に応じて画像を描画する。

        プレイ中は背景を先に描画し、その上に主人公を重ねる。

        Args:
            screen: 描画先のPygame画面。
        """
        screen.fill("black")  # 前のフレームが残らないよう画面を黒で塗る
        if self.state in (State.TITLE, State.END):
            image = self.title if self.state == State.TITLE else self.ending  # 状態に合った画像を選ぶ
            screen.blit(image, image.get_rect(center=screen.get_rect().center))  # 画面中央に画像を描く
            return

        self.route.draw(screen, self.distance)  # 移動距離に応じて背景を描く

        # 開発用：現在の移動距離を表示
        # あとで必ず消す！
        font = pg.font.SysFont(None, 30)
        current_position = self.distance
        text = font.render(f"Position: {current_position:.1f}px", True, (255, 0, 0))
        screen.blit(text, (10, 10))

        # screen.blit(self.player, self.player.get_rect(midbottom=PLAYER_BOTTOM))

        # 主人公を上下に動かす
        # 画像を画面の下に埋め込むようにする。
        image_offset = 0 # 画像が持ち上がる高さ
        sink_height = 5 # 画面の下に埋め込む深さ
        step = 80 # 歩く間隔 (数字が大きいほどsinがゆっくり変化するので、主人公がゆっくり歩く)
        if self.walking:
            image_offset = abs(math.sin(self.distance / step * math.pi)) * sink_height
        x, y = PLAYER_BOTTOM
        screen.blit(self.player, self.player.get_rect(midbottom=(x, y + sink_height - round(image_offset))))


def main():
    """Pygameを初期化し、ゲームループを実行する。

    入力の確認、ゲーム状態の更新、画面描画を繰り返す。
    ウィンドウを閉じるかESCキーを押すと終了する。
    """
    
    screen = pg.display.set_mode((WIDTH, HEIGHT))  # ゲームウィンドウを作成する
    clock = pg.time.Clock()  # FPSと経過時間を管理する
    game = Game()  # ゲーム本体を作成する
    while True:  # ゲーム終了まで繰り返すメインループ
        seconds = min(clock.tick(60) / 1000, 0.05)  # 最大60FPS。経過時間を秒に変換し、0.05秒を上限とする
        for event in pg.event.get():  # 入力イベントを順番に確認する
            if event.type == pg.QUIT:  # ウィンドウを閉じる操作
                return
            if event.type == pg.KEYDOWN:  # キーが押された瞬間
                if event.key == pg.K_ESCAPE:  # ESCキーでゲームを終了する
                    return
                game.key_down(event.key)  # その他のキー入力をGameクラスに渡す
        game.update(seconds, pg.key.get_pressed()[pg.K_LEFT])  # 左キーの押下状態で移動を更新する
        game.sound.update(game.state, game.scene, pg.key.get_pressed()[pg.K_LEFT])
        game.draw(screen)  # 現在の状態を描画する
        pg.display.flip()  # 描画した内容を画面に反映する


if __name__ == "__main__":  # このファイルが直接実行された場合だけ
    pg.init()
    main()  # ゲームを開始する
    pg.quit()
    sys.exit()
