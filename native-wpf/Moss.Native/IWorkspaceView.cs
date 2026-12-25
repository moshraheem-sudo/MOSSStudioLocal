using System.Windows;

namespace Moss.Native;

/// <summary>Contract for internal workspaces hosted inside MainWindow.</summary>
public interface IWorkspaceView
{
    /// <summary>False while a background operation must not be interrupted by navigation.</summary>
    bool CanClose();
    /// <summary>Called when the user navigates back; release resources and cancel work.</summary>
    void OnClosed();
}
