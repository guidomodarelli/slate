"""Camera: variety of zoom levels."""
from layout_checks import visibility_runs
from reel_contracts import KIND_FACE
from thresholds import MIN_LAYOUT_ISSUE_SECONDS
from ..constants import MAX_PRESENTER_GAP_SECONDS, MIN_LINT_SECONDS, MIN_ZOOM_LEVELS
from ..measures import zoom_levels
from ..model import CAMERA_LAYER, INFO, WARNING, ON_CAMERA, Finding, rule


@rule("camera.few-zoom-levels", "poca variedad de planos de zoom", scope=ON_CAMERA, needs_layout=True, layer=CAMERA_LAYER)
def check_zoom_levels(context):
    if context.duration < MIN_LINT_SECONDS:
        return []
    levels = zoom_levels(context.elements, context.fps)
    if levels is None:
        return [Finding("camera.few-zoom-levels", INFO, "el layout no trae la cara: no pude medir el zoom",
                        "renderizá con el motor kinético actual")]
    if levels >= MIN_ZOOM_LEVELS:
        return []
    return [Finding("camera.few-zoom-levels", WARNING,
                    f"la cámara usa {levels} plano(s) de zoom distinto(s) y se piden al menos {MIN_ZOOM_LEVELS}: "
                    "ancho y cerrado solos se vuelven predecibles",
                    "sumá un tercer encuadre en el FramingTimeline del plan (styles/kinetic/framing.py): un plano muy "
                    "cerrado en la palabra de énfasis, o un acercamiento lento dentro de una toma")]


@rule("camera.presenter", "apertura y regresos a cámara", needs_layout=True)
def check_presenter(context):
    if not context.reel_preferences or not context.reel_preferences.recurring_presenter:
        return
    faces = context.of_kind(KIND_FACE)
    frames = sorted({frame for face in faces for frame in face.boxes})
    if not any(0 in face.boxes and 0 not in face.secondary_face_frames for face in faces):
        yield Finding("camera.presenter", WARNING, "Falta la cara principal al abrir.",
                      "Verificá la toma y el registro de cara desde el primer cuadro.")
    # A surviving eye point alone cannot establish that the entire inset fits.
    clipped = {frame for face in faces for frame, (left, _, right, _) in face.boxes.items()
               if frame in face.secondary_face_frames and (left < 0 or right > context.size[0])}
    for first, last in visibility_runs(clipped):
        if last + 1 - first >= context.fps * MIN_LAYOUT_ISSUE_SECONDS:
            span = first / context.fps, (last + 1) / context.fps
            yield Finding("camera.presenter", WARNING,
                          f"El rostro secundario sale del borde lateral entre {span[0]:.2f} y {span[1]:.2f} s.",
                          "Contrastá con la toma. Si ya viene cortada, adelantá el regreso o cubrí el tramo con la acción.",
                          (span,))
    previous = -1
    for frame in [*frames, round(context.duration * context.fps)]:
        start, end = (previous + 1) / context.fps, frame / context.fps
        if end - start >= MAX_PRESENTER_GAP_SECONDS:
            yield Finding("camera.presenter", WARNING, f"Sin presentador entre {start:.2f} y {end:.2f} s.",
                          "Volvé a cámara o integrá el rostro en la demostración. Verificá el recorte.", ((start, end),))
        previous = frame
