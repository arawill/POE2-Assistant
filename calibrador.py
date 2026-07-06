import cv2
import json
import os

IMAGE_PATH = "data/inventario.png"
CONFIG_PATH = "data/config_zonas.json"

CURRENCY_LIST = [
    "orb_of_augmentation",
    "greater_orb_of_augmentation",
    "perfect_orb_of_augmentation",
    "orb_of_transmutation",
    "greater_orb_of_transmutation",
    "perfect_orb_of_transmutation",
    "regal_orb",
    "greater_regal_orb",
    "perfect_regal_orb",
    "exalted_orb",
    "greater_exalted_orb",
    "perfect_exalted_orb",
    "chaos_orb",
    "greater_chaos_orb",
    "perfect_chaos_orb",
    "vaal_orb",
    "orb_of_alchemy",
    "divine_orb",
    "orb_of_chance",
    "orb_of_annulment",
    "artificers_orb",
    "fracturing_orb",
    "hinekoras_lock",
    "mirror_of_kalandra",
    "lesser_jewellers_orb",
    "greater_jewellers_orb",
    "perfect_jewellers_orb",
    "transmutation_shard",
    "regal_shard",
    "artificers_shard",
    "chance_shard",
    "armourers_scrap",
    "blacksmith_whetstone",
    "arcanists_etcher",
    "glassblowers_bauble",
    "gemcutters_prism",
    "scroll_of_wisdom"
]

drawing = False
start_x = 0
start_y = 0
current_rect = None

if not os.path.exists(IMAGE_PATH):
    print(f"No existe {IMAGE_PATH}")
    exit()

image = cv2.imread(IMAGE_PATH)

if image is None:
    print("No se pudo abrir la imagen")
    exit()

if os.path.exists(CONFIG_PATH):
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        saved_data = json.load(f)
else:
    saved_data = {}


def redraw_screen(currency_name):
    global display_image

    display_image = image.copy()

    cv2.putText(
        display_image,
        f"{current_index + 1}/{len(CURRENCY_LIST)} - {currency_name}",
        (20, 45),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (0, 255, 255),
        2
    )

    cv2.putText(
        display_image,
        "ENTER = guardar/siguiente | BACKSPACE = anterior | ESC = salir",
        (20, 85),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2
    )

    if current_rect is not None:
        x1, y1, x2, y2 = current_rect

        cv2.rectangle(
            display_image,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

    cv2.imshow("Calibrador", display_image)


def mouse_callback(event, x, y, flags, param):
    global drawing
    global start_x
    global start_y
    global current_rect
    global display_image

    if event == cv2.EVENT_LBUTTONDOWN:
        drawing = True
        start_x = x
        start_y = y

    elif event == cv2.EVENT_MOUSEMOVE and drawing:
        temp = display_image.copy()

        cv2.rectangle(
            temp,
            (start_x, start_y),
            (x, y),
            (0, 255, 0),
            2
        )

        cv2.imshow("Calibrador", temp)

    elif event == cv2.EVENT_LBUTTONUP:
        drawing = False

        x1 = min(start_x, x)
        y1 = min(start_y, y)
        x2 = max(start_x, x)
        y2 = max(start_y, y)

        current_rect = [x1, y1, x2, y2]

        redraw_screen(
            CURRENCY_LIST[current_index]
        )


cv2.namedWindow(
    "Calibrador",
    cv2.WINDOW_NORMAL
)

cv2.setWindowProperty(
    "Calibrador",
    cv2.WND_PROP_FULLSCREEN,
    cv2.WINDOW_FULLSCREEN
)

cv2.setMouseCallback(
    "Calibrador",
    mouse_callback
)

current_index = 0

while current_index < len(CURRENCY_LIST):

    currency = CURRENCY_LIST[current_index]

    if currency in saved_data:
        current_rect = saved_data[currency]
    else:
        current_rect = None

    redraw_screen(currency)

    while True:

        key = cv2.waitKey(10) & 0xFF
        #print(key, current_rect)

        # ENTER
        if key == 13:

            if current_rect is None:
                print(f"{currency}: no tiene ROI")
                continue

            saved_data[currency] = current_rect

            with open(
                CONFIG_PATH,
                "w",
                encoding="utf-8"
            ) as f:
                json.dump(
                    saved_data,
                    f,
                    indent=4
                )
                
            print("ANTES:", current_index)
            current_index += 1
            print("DESPUES:", current_index)
            break

        # BACKSPACE
        elif key == 8:

            if current_index > 0:
                current_index -= 1

            break

        # ESC
        elif key == 27:
            cv2.destroyAllWindows()
            exit()

cv2.destroyAllWindows()

print()
print("Calibración completada correctamente.")
print(f"Configuración guardada en {CONFIG_PATH}")