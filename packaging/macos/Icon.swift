import AppKit
let output = CommandLine.arguments[1]
try FileManager.default.createDirectory(atPath:output,withIntermediateDirectories:true)
for size in [16,32,128,256,512] {
 for scale in [1,2] {
  let pixels = size*scale
  let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
  bitmap.size = NSSize(width:pixels,height:pixels)
  NSGraphicsContext.saveGraphicsState();NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
  let p = CGFloat(pixels)
  NSColor(calibratedRed:0.08,green:0.14,blue:0.16,alpha:1).setFill()
  NSBezierPath(roundedRect:NSRect(x:p*0.08,y:p*0.08,width:p*0.84,height:p*0.84),xRadius:p*0.18,yRadius:p*0.18).fill()
  let text = "♠" as NSString
  let attrs:[NSAttributedString.Key:Any] = [.font:NSFont.systemFont(ofSize:p*0.72,weight:.medium),.foregroundColor:NSColor(calibratedRed:0.78,green:0.68,blue:0.46,alpha:1)]
  let bounds = text.size(withAttributes:attrs);text.draw(at:NSPoint(x:(p-bounds.width)/2,y:(p-bounds.height)/2+p*0.03),withAttributes:attrs)
  NSGraphicsContext.restoreGraphicsState()
  let name = "icon_\(size)x\(size)\(scale == 2 ? "@2x" : "").png"
  try bitmap.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:output).appendingPathComponent(name))
 }
}
