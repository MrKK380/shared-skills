[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$Background,
    [Parameter(Mandatory)][string]$Output,
    [ValidateRange(1, 12000)][int]$Width,
    [ValidateRange(1, 12000)][int]$Height,
    [ValidateRange(0, 11999)][int]$SubjectX,
    [ValidateRange(0, 11999)][int]$SubjectY,
    [ValidateRange(0.001, 20.0)][double]$Scale
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'This compositor requires PowerShell 7 on Windows.' }
if ($PSBoundParameters.ContainsKey('Width') -ne $PSBoundParameters.ContainsKey('Height')) {
    throw 'Specify Width and Height together.'
}

$outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
if ([IO.Path]::GetExtension($outputPath) -ine '.png') { throw 'Output must end in .png.' }
if (Test-Path -LiteralPath $outputPath) { throw 'Output already exists. Choose a new versioned filename.' }

Add-Type -AssemblyName System.Drawing.Common

if (-not ('SkuBackgroundPixels' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;

public static class SkuBackgroundPixels
{
    public static string ExtractForeground(byte[] pixels, int width, int height)
    {
        bool hasTransparent = false;
        bool hasPartialAlpha = false;
        for (int index = 3; index < pixels.Length; index += 4)
        {
            hasTransparent |= pixels[index] == 0;
            hasPartialAlpha |= pixels[index] > 0 && pixels[index] < 255;
        }
        if (hasTransparent) return "source-alpha";
        if (hasPartialAlpha)
            throw new InvalidOperationException("The image has partial alpha across an opaque frame. Supply an isolated transparent PNG.");

        const int borderTolerance = 12;
        const int comparisonTolerance = 28;
        for (int x = 0; x < width; x++)
        {
            CheckBorder(pixels, x, borderTolerance);
            CheckBorder(pixels, (height - 1) * width + x, borderTolerance);
        }
        for (int y = 1; y < height - 1; y++)
        {
            CheckBorder(pixels, y * width, borderTolerance);
            CheckBorder(pixels, y * width + width - 1, borderTolerance);
        }

        int backgroundCount;
        bool[] background = FloodBackground(pixels, width, height, borderTolerance, out backgroundCount);
        int comparisonCount;
        FloodBackground(pixels, width, height, comparisonTolerance, out comparisonCount);

        // Material silhouette changes under a mild tolerance increase indicate an ambiguous edge.
        int foregroundCount = width * height - backgroundCount;
        if (foregroundCount == 0 || comparisonCount - backgroundCount > foregroundCount * 0.03)
            throw new InvalidOperationException("The solid background cannot be isolated reliably. Supply a transparent PNG or a clearer original.");

        for (int index = 0; index < background.Length; index++)
            if (background[index]) pixels[index * 4 + 3] = 0;
        return "solid-background";
    }

    private static int DistanceFromCorner(byte[] pixels, int index)
    {
        int offset = index * 4;
        return Math.Max(Math.Abs(pixels[offset] - pixels[0]),
            Math.Max(Math.Abs(pixels[offset + 1] - pixels[1]), Math.Abs(pixels[offset + 2] - pixels[2])));
    }

    private static void CheckBorder(byte[] pixels, int index, int tolerance)
    {
        if (DistanceFromCorner(pixels, index) > tolerance)
            throw new InvalidOperationException("The frame edges are not a single solid color. Supply a transparent PNG or a clearer original.");
    }

    private static bool[] FloodBackground(byte[] pixels, int width, int height, int tolerance, out int count)
    {
        var visited = new bool[width * height];
        var pending = new Queue<int>();
        visited[0] = true;
        pending.Enqueue(0);
        count = 0;
        while (pending.Count > 0)
        {
            int index = pending.Dequeue();
            count++;
            int x = index % width;
            if (x > 0) Visit(index - 1, pixels, tolerance, visited, pending);
            if (x < width - 1) Visit(index + 1, pixels, tolerance, visited, pending);
            if (index >= width) Visit(index - width, pixels, tolerance, visited, pending);
            if (index < visited.Length - width) Visit(index + width, pixels, tolerance, visited, pending);
        }
        return visited;
    }

    private static void Visit(int index, byte[] pixels, int tolerance, bool[] visited, Queue<int> pending)
    {
        if (visited[index] || DistanceFromCorner(pixels, index) > tolerance) return;
        visited[index] = true;
        pending.Enqueue(index);
    }

    public static int[] GetBounds(byte[] pixels, int width, int height)
    {
        int left = width, top = height, right = -1, bottom = -1;
        for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++)
        {
            if (pixels[(y * width + x) * 4 + 3] == 0) continue;
            left = Math.Min(left, x);
            right = Math.Max(right, x);
            top = Math.Min(top, y);
            bottom = Math.Max(bottom, y);
        }
        if (right < 0) throw new InvalidOperationException("The source contains no visible subject.");
        return new[] { left, top, right - left + 1, bottom - top + 1 };
    }

    public static void Composite(byte[] background, int canvasWidth, byte[] subject, int sourceWidth,
        int[] bounds, int destinationX, int destinationY)
    {
        for (int y = 0; y < bounds[3]; y++)
        for (int x = 0; x < bounds[2]; x++)
        {
            int sourceOffset = ((y + bounds[1]) * sourceWidth + x + bounds[0]) * 4;
            int destinationOffset = ((y + destinationY) * canvasWidth + x + destinationX) * 4;
            int alpha = subject[sourceOffset + 3];
            if (alpha == 0) continue;

            for (int channel = 0; channel < 3; channel++)
            {
                int original = subject[sourceOffset + channel];
                int backdrop = background[destinationOffset + channel];
                background[destinationOffset + channel] =
                    (byte)((original * alpha + backdrop * (255 - alpha) + 127) / 255);
            }
        }
    }
}
'@
}

function Open-OrientedImage {
    param([string]$Path)

    $filePath = (Get-Item -LiteralPath $Path).FullName
    $image = [System.Drawing.Image]::FromFile($filePath, $true)
    try {
        if ($image.PropertyIdList -contains 0x0112) {
            $orientation = $image.GetPropertyItem(0x0112).Value[0]
            $rotations = @{
                2 = 'RotateNoneFlipX'; 3 = 'Rotate180FlipNone'; 4 = 'Rotate180FlipX'
                5 = 'Rotate90FlipX'; 6 = 'Rotate90FlipNone'; 7 = 'Rotate270FlipX'; 8 = 'Rotate270FlipNone'
            }
            if ($rotations.ContainsKey([int]$orientation)) {
                $image.RotateFlip([System.Drawing.RotateFlipType]$rotations[[int]$orientation])
            }
        }
        return $image
    } catch {
        $image.Dispose()
        throw
    }
}

function Read-BitmapPixels {
    param([System.Drawing.Bitmap]$Bitmap)

    $rect = [System.Drawing.Rectangle]::new(0, 0, $Bitmap.Width, $Bitmap.Height)
    $data = $Bitmap.LockBits($rect, 'ReadOnly', 'Format32bppArgb')
    try {
        $rowSize = $Bitmap.Width * 4
        $pixels = [byte[]]::new($rowSize * $Bitmap.Height)
        for ($y = 0; $y -lt $Bitmap.Height; $y++) {
            [Runtime.InteropServices.Marshal]::Copy([IntPtr]::Add($data.Scan0, $y * $data.Stride), $pixels, $y * $rowSize, $rowSize)
        }
        return ,$pixels
    } finally {
        $Bitmap.UnlockBits($data)
    }
}

function Write-BitmapPixels {
    param([System.Drawing.Bitmap]$Bitmap, [byte[]]$Pixels)

    $rect = [System.Drawing.Rectangle]::new(0, 0, $Bitmap.Width, $Bitmap.Height)
    $data = $Bitmap.LockBits($rect, 'WriteOnly', 'Format32bppArgb')
    try {
        $rowSize = $Bitmap.Width * 4
        for ($y = 0; $y -lt $Bitmap.Height; $y++) {
            [Runtime.InteropServices.Marshal]::Copy($Pixels, $y * $rowSize, [IntPtr]::Add($data.Scan0, $y * $data.Stride), $rowSize)
        }
    } finally {
        $Bitmap.UnlockBits($data)
    }
}

function Draw-ImageRegion {
    param(
        [System.Drawing.Bitmap]$Target,
        [System.Drawing.Image]$Image,
        [System.Drawing.RectangleF]$Region,
        [switch]$Opaque
    )

    $graphics = [System.Drawing.Graphics]::FromImage($Target)
    $attributes = [System.Drawing.Imaging.ImageAttributes]::new()
    try {
        $graphics.InterpolationMode = 'HighQualityBicubic'
        $graphics.PixelOffsetMode = 'Half'
        $attributes.SetWrapMode([System.Drawing.Drawing2D.WrapMode]::TileFlipXY)
        if ($Opaque) {
            $graphics.Clear([System.Drawing.Color]::White)
        } else {
            $graphics.CompositingMode = 'SourceCopy'
        }
        $destination = [System.Drawing.Rectangle]::new(0, 0, $Target.Width, $Target.Height)
        $graphics.DrawImage($Image, $destination, $Region.X, $Region.Y, $Region.Width, $Region.Height,
            [System.Drawing.GraphicsUnit]::Pixel, $attributes)
    } finally {
        $attributes.Dispose()
        $graphics.Dispose()
    }
}

$sourceImage = $backgroundImage = $canvas = $maskedImage = $scaledImage = $null
$temporaryPath = $null
try {
    $sourceImage = Open-OrientedImage $Source
    if ($sourceImage -isnot [System.Drawing.Bitmap]) { throw 'Source must be a raster image.' }
    $sourceWidth = $sourceImage.Width
    $sourcePixels = Read-BitmapPixels $sourceImage
    $extraction = [SkuBackgroundPixels]::ExtractForeground($sourcePixels, $sourceWidth, $sourceImage.Height)
    $bounds = [SkuBackgroundPixels]::GetBounds($sourcePixels, $sourceWidth, $sourceImage.Height)

    $resizeCanvas = $PSBoundParameters.ContainsKey('Width')
    if (-not $resizeCanvas) {
        $Width = $sourceWidth
        $Height = $sourceImage.Height
    }
    if (-not $PSBoundParameters.ContainsKey('Scale')) {
        $Scale = [Math]::Min(1, [Math]::Min($Width / $bounds[2], $Height / $bounds[3]))
    }
    $subjectWidth = [Math]::Max(1, [int][Math]::Round($bounds[2] * $Scale))
    $subjectHeight = [Math]::Max(1, [int][Math]::Round($bounds[3] * $Scale))
    if (-not $PSBoundParameters.ContainsKey('SubjectX')) {
        $SubjectX = if ($Width -ne $sourceWidth -or $subjectWidth -ne $bounds[2]) {
            [int][Math]::Floor(($Width - $subjectWidth) / 2)
        } else { $bounds[0] }
    }
    if (-not $PSBoundParameters.ContainsKey('SubjectY')) {
        $SubjectY = if ($Height -ne $sourceImage.Height -or $subjectHeight -ne $bounds[3]) {
            [int][Math]::Floor(($Height - $subjectHeight) / 2)
        } else { $bounds[1] }
    }
    if ($SubjectX -lt 0 -or $SubjectY -lt 0 -or $SubjectX + $subjectWidth -gt $Width -or $SubjectY + $subjectHeight -gt $Height) {
        throw 'The requested layout clips the subject. Adjust the canvas, position or scale.'
    }

    $resampled = $subjectWidth -ne $bounds[2] -or $subjectHeight -ne $bounds[3]
    if ($resampled) {
        $maskedImage = [System.Drawing.Bitmap]::new($sourceWidth, $sourceImage.Height, 'Format32bppArgb')
        Write-BitmapPixels $maskedImage $sourcePixels
        $scaledImage = [System.Drawing.Bitmap]::new($subjectWidth, $subjectHeight, 'Format32bppArgb')
        $subjectRegion = [System.Drawing.RectangleF]::new($bounds[0], $bounds[1], $bounds[2], $bounds[3])
        Draw-ImageRegion $scaledImage $maskedImage $subjectRegion
        $sourcePixels = Read-BitmapPixels $scaledImage
        $sourceWidth = $subjectWidth
        $bounds = @(0, 0, $subjectWidth, $subjectHeight)
    }

    $backgroundImage = Open-OrientedImage $Background
    $coverScale = [Math]::Max($Width / $backgroundImage.Width, $Height / $backgroundImage.Height)
    $coverWidth = $Width / $coverScale
    $coverHeight = $Height / $coverScale
    $backgroundRegion = [System.Drawing.RectangleF]::new(
        ($backgroundImage.Width - $coverWidth) / 2, ($backgroundImage.Height - $coverHeight) / 2, $coverWidth, $coverHeight)
    $canvas = [System.Drawing.Bitmap]::new($Width, $Height, 'Format32bppArgb')
    Draw-ImageRegion $canvas $backgroundImage $backgroundRegion -Opaque
    $canvasPixels = Read-BitmapPixels $canvas
    [SkuBackgroundPixels]::Composite($canvasPixels, $Width, $sourcePixels, $sourceWidth, $bounds, $SubjectX, $SubjectY)
    Write-BitmapPixels $canvas $canvasPixels

    $outputDirectory = [IO.Path]::GetDirectoryName($outputPath)
    $null = [IO.Directory]::CreateDirectory($outputDirectory)
    $temporaryPath = [IO.Path]::Combine($outputDirectory, ".$([Guid]::NewGuid().ToString('N')).png")
    $canvas.Save($temporaryPath, [System.Drawing.Imaging.ImageFormat]::Png)
    [IO.File]::Move($temporaryPath, $outputPath)

    [pscustomobject]@{
        Output = $outputPath
        Width = $Width
        Height = $Height
        Extraction = $extraction
        SubjectBounds = @($SubjectX, $SubjectY, $subjectWidth, $subjectHeight)
        SubjectResampled = $resampled
    } | ConvertTo-Json -Compress
} finally {
    foreach ($image in @($sourceImage, $backgroundImage, $canvas, $maskedImage, $scaledImage)) {
        if ($null -ne $image) { $image.Dispose() }
    }
    if ($temporaryPath) { [IO.File]::Delete($temporaryPath) }
}
