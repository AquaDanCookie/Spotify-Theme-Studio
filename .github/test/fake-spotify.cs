// Stands in for Spotify.exe, so the Studio has a process to close and start again.
using System.Threading;

static class FakeSpotify
{
    static void Main()
    {
        Thread.Sleep(Timeout.Infinite);
    }
}
