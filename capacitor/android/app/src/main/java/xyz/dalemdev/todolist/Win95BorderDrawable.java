package xyz.dalemdev.todolist;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;

final class Win95BorderDrawable extends Drawable {

    static final int WINDOW = 0;
    static final int BUTTON = 1;
    static final int BUTTON_PRESSED = 2;

    private static final int WHITE = 0xFFFFFFFF;
    private static final int BLACK = 0xFF000000;
    private static final int FACE = 0xFFC3C3C3;
    private static final int LIGHT = 0xFFDFDFDF;
    private static final int DARK = 0xFF808080;
    private static final int GREY = 0xFF808080;
    private static final int BUTTON_LIGHT = 0xFFDEDEDE;

    private final int kind;
    private final float unit;
    private final Paint paint = new Paint();

    Win95BorderDrawable(int kind, float density) {
        this.kind = kind;
        this.unit = density;
    }

    @Override
    public void draw(Canvas canvas) {
        Rect b = getBounds();
        fill(canvas, b.left, b.top, b.right, b.bottom, FACE);
        if (kind == WINDOW) {
            ring(canvas, b, 0, 2, WHITE, BLACK);
            ring(canvas, b, 2, 1, LIGHT, DARK);
        } else if (kind == BUTTON) {
            ring(canvas, b, 0, 2, WHITE, BLACK);
            ring(canvas, b, 2, 2, BUTTON_LIGHT, GREY);
        } else {
            ring(canvas, b, 0, 2, BLACK, WHITE);
            ring(canvas, b, 2, 2, GREY, BUTTON_LIGHT);
        }
    }

    private void ring(Canvas canvas, Rect b, int offsetDp, int thicknessDp, int topLeft, int bottomRight) {
        float o = offsetDp * unit;
        float t = thicknessDp * unit;
        float l = b.left + o;
        float tp = b.top + o;
        float r = b.right - o;
        float bt = b.bottom - o;
        fill(canvas, l, tp, r - t, tp + t, topLeft);
        fill(canvas, l, tp, l + t, bt - t, topLeft);
        fill(canvas, l + t, bt - t, r, bt, bottomRight);
        fill(canvas, r - t, tp + t, r, bt, bottomRight);
    }

    private void fill(Canvas canvas, float l, float t, float r, float b, int color) {
        paint.setColor(color);
        canvas.drawRect(l, t, r, b, paint);
    }

    @Override
    public void setAlpha(int alpha) {
        paint.setAlpha(alpha);
    }

    @Override
    public void setColorFilter(ColorFilter colorFilter) {
        paint.setColorFilter(colorFilter);
    }

    @Override
    public int getOpacity() {
        return PixelFormat.OPAQUE;
    }
}
