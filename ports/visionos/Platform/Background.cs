using System.Runtime.InteropServices;
using Foundation;

namespace UIKit;

public partial class UIApplication
{
    [DllImport("__Internal")] private static extern void NACompleteFetch(ObjCHandle reply, UIBackgroundFetchResult result);
    [DllImport("__Internal")] private static extern void NACompleteSession(ObjCHandle reply);
    [DllImport("__Internal")] private static extern void NACompleteWatch(ObjCHandle reply, ObjCHandle response);

    private static async Task DispatchNotification(UIApplication app, NSDictionary userInfo, ObjCHandle reply)
    {
        var result = UIBackgroundFetchResult.Failed;
        try { result = await application!.DidReceiveRemoteNotificationAsync(app, userInfo).ConfigureAwait(false); }
        catch (Exception error) { Console.Error.WriteLine(error); }
        finally
        {
            using (reply) NACompleteFetch(reply, result);
        }
    }

    private static async Task DispatchSession(UIApplication app, string identifier, ObjCHandle reply)
    {
        try { await application!.HandleEventsForBackgroundURLSessionAsync(app, identifier).ConfigureAwait(false); }
        catch (Exception error) { Console.Error.WriteLine(error); }
        finally
        {
            using (reply) NACompleteSession(reply);
        }
    }

    private static async Task DispatchWatch(UIApplication app, NSDictionary? info, ObjCHandle reply)
    {
        using (reply)
        {
            try
            {
                var result = await application!.HandleWatchKitExtensionRequestAsync(app, info).ConfigureAwait(false);
                NACompleteWatch(reply, HandleOf(result));
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                NACompleteWatch(reply, ObjCHandle.Nil);
            }
        }
    }
}
