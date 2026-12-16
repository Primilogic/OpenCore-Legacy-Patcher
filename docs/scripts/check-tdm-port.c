// Read-only check of the DisplayPort output class expected by the legacy EDM path.
// Build with xcrun --sdk macosx clang -framework IOKit -framework CoreFoundation check-tdm-port.c -o check-tdm-port
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <stdio.h>

static void show_class_chain(io_object_t client) {
    CFStringRef name = IOObjectCopyClass(client);
    while (name) {
        char buf[256];
        if (CFStringGetCString(name, buf, sizeof(buf), kCFStringEncodingUTF8))
            printf("%s", buf);
        CFStringRef parent = IOObjectCopySuperclassForClass(name);
        CFRelease(name);
        if (parent) printf(" -> ");
        name = parent;
    }
    puts("");
}

int main(void) {
    io_iterator_t ports;
    if (IOServiceGetMatchingServices(kIOMainPortDefault,
            IOServiceMatching("IOThunderboltPort"), &ports) != KERN_SUCCESS) {
        fputs("Cannot enumerate Thunderbolt ports.\n", stderr);
        return 1;
    }
    unsigned outputs = 0, matches = 0, unknown = 0;
    io_service_t port;
    while ((port = IOIteratorNext(ports))) {
        int type = 0;
        CFTypeRef prop = IORegistryEntryCreateCFProperty(port,
            CFSTR("Adapter Type"), kCFAllocatorDefault, 0);
        if (!prop || CFGetTypeID(prop) != CFNumberGetTypeID() ||
            !CFNumberGetValue(prop, kCFNumberIntType, &type)) ++unknown;
        if (prop) CFRelease(prop);
        if (type == 0xe0102) {
            ++outputs;
            io_name_t location = "?";
            IORegistryEntryGetLocationInPlane(port, kIOServicePlane, location);
            printf("Output port %s, type 0x%x\n", location, type);
            io_iterator_t children;
            if (IORegistryEntryGetChildIterator(port, kIOServicePlane, &children) == KERN_SUCCESS) {
                const char *required = "AppleThunderboltDPOutAdapter";
                boolean_t found = false, match = false;
                io_registry_entry_t client;
                while ((client = IOIteratorNext(children))) {
                    found = true;
                    show_class_chain(client);
                    if (IOObjectConformsTo(client, required)) match = true;
                    if (!IOObjectConformsTo(client, "IOService")) ++unknown;
                    IOObjectRelease(client);
                }
                if (!found || !IOIteratorIsValid(children)) {
                    puts("Incomplete client enumeration.");
                    ++unknown;
                } else {
                    printf("Conforms to %s? %s\n", required, match ? "yes" : "no");
                    matches += !!match;
                }
                IOObjectRelease(children);
            } else {
                puts("Cannot enumerate clients.");
                ++unknown;
            }
        }
        IOObjectRelease(port);
    }
    if (!IOIteratorIsValid(ports)) ++unknown;
    IOObjectRelease(ports);
    printf("Output ports %u, class matches %u, unresolved checks %u\n",
           outputs, matches, unknown);
    puts("Snapshot only. No activation was requested or return code measured.");
    return unknown ? 2 : 0;
}
