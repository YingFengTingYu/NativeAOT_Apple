using System.Runtime.InteropServices;

namespace CoreGraphics
{
    [StructLayout(LayoutKind.Sequential)]
    public readonly record struct CGPoint(double X, double Y);

    [StructLayout(LayoutKind.Sequential)]
    public readonly record struct CGAffineTransform(double A, double B, double C, double D, double Tx, double Ty);

    [StructLayout(LayoutKind.Sequential)]
    public readonly record struct CGSize(double Width, double Height);

    [StructLayout(LayoutKind.Sequential)]
    public readonly record struct CGRect(CGPoint Origin, CGSize Size)
    {
        public CGRect(double x, double y, double width, double height) : this(new(x, y), new(width, height)) { }
        public double X => Origin.X;
        public double Y => Origin.Y;
        public double Width => Size.Width;
        public double Height => Size.Height;
    }
}

namespace UIKit
{
    [StructLayout(LayoutKind.Sequential)]
    public readonly record struct UIEdgeInsets(double Top, double Left, double Bottom, double Right);

    public enum NSTextAlignment : long { Left, Center, Right, Justified, Natural }
    public enum UILayoutConstraintAxis : long { Horizontal, Vertical }
    public enum UIStackViewDistribution : long { Fill, FillEqually, FillProportionally, EqualSpacing, EqualCentering }
    public enum UIStackViewAlignment : long { Fill, Leading, Top = Leading, FirstBaseline, Center, Trailing, Bottom = Trailing, LastBaseline }
    public enum UIWindowSceneResizingRestrictions : long { Unspecified, None, Uniform, Freeform }
    public enum UISceneActivationState : long { Unattached = -1, ForegroundActive, ForegroundInactive, Background }
    public enum UIUserInterfaceStyle : long { Unspecified, Light, Dark }
    public enum UIViewContentMode : long { ScaleToFill, ScaleAspectFit, ScaleAspectFill, Redraw, Center, Top, Bottom, Left, Right, TopLeft, TopRight, BottomLeft, BottomRight }
    [Flags]
    public enum UIControlState : ulong { Normal = 0, Highlighted = 1, Disabled = 2, Selected = 4, Focused = 8 }
    [Flags]
    public enum UIViewAutoresizing : ulong { None = 0, FlexibleLeftMargin = 1, FlexibleWidth = 2, FlexibleRightMargin = 4, FlexibleTopMargin = 8, FlexibleHeight = 16, FlexibleBottomMargin = 32 }
}
