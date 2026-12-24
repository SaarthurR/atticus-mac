// Mac tests only: GitHub's Macs have a small plain display. This gives the machine a Retina one, 1440x900 points, for as
// long as it runs, and makes the real display mirror it so there is one screen.
#import <AppKit/AppKit.h>
@interface CGVirtualDisplayDescriptor : NSObject
@property(strong) dispatch_queue_t queue; @property(strong) NSString *name;
@property unsigned int maxPixelsWide, maxPixelsHigh, productID, vendorID, serialNum;
@property CGSize sizeInMillimeters;
@end
@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(unsigned int)w height:(unsigned int)h refreshRate:(double)hz;
@end
@interface CGVirtualDisplaySettings : NSObject
@property unsigned int hiDPI; @property(strong) NSArray *modes;
@end
@interface CGVirtualDisplay : NSObject
@property(readonly) unsigned int displayID;
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)d;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)s;
@end
int main(void) { @autoreleasepool {
    CGDirectDisplayID real = CGMainDisplayID();
    CGVirtualDisplayDescriptor *d = [NSClassFromString(@"CGVirtualDisplayDescriptor") new];
    d.queue = dispatch_get_main_queue(); d.name = @"Test Retina"; d.maxPixelsWide = 2880; d.maxPixelsHigh = 1800;
    d.sizeInMillimeters = CGSizeMake(300, 188); d.productID = 1; d.vendorID = 0x1234; d.serialNum = 1;
    CGVirtualDisplay *v = [[NSClassFromString(@"CGVirtualDisplay") alloc] initWithDescriptor:d];
    CGVirtualDisplaySettings *s = [NSClassFromString(@"CGVirtualDisplaySettings") new];
    s.hiDPI = 1; s.modes = @[[[NSClassFromString(@"CGVirtualDisplayMode") alloc] initWithWidth:1440 height:900 refreshRate:60]];
    BOOL ok = [v applySettings:s];
    printf("virtual display %u applied %d\n", v.displayID, ok); fflush(stdout);
    if (!ok || !v.displayID) return 1;
    sleep(2);
    CGDisplayConfigRef c; CGBeginDisplayConfiguration(&c);
    NSArray *modes = CFBridgingRelease(CGDisplayCopyAllDisplayModes(v.displayID, (__bridge CFDictionaryRef)@{(__bridge id)kCGDisplayShowDuplicateLowResolutionModes: @YES}));
    for (id m in modes) { CGDisplayModeRef mode = (__bridge CGDisplayModeRef)m;
        if (CGDisplayModeGetWidth(mode) == 1440 && CGDisplayModeGetPixelWidth(mode) == 2880) CGConfigureDisplayWithDisplayMode(c, v.displayID, mode, NULL); }
    CGConfigureDisplayMirrorOfDisplay(c, real, v.displayID);
    printf("mirror result %d\n", CGCompleteDisplayConfiguration(c, kCGConfigureForSession));
    sleep(1);
    CGDisplayModeRef now = CGDisplayCopyDisplayMode(CGMainDisplayID());
    printf("ready: main %u, %zux%zu points, %zu pixels wide\n", CGMainDisplayID(), CGDisplayModeGetWidth(now), CGDisplayModeGetHeight(now), CGDisplayModeGetPixelWidth(now)); fflush(stdout);
    dispatch_main();
} }
