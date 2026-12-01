// Animated Wallpaper for KDE Plasma: plays the active theme's video on the desktop.
//
// The video fills the screen at its own shape (the overflow is cut off evenly, never stretched) and
// loops.  It pauses while you paused it, while the pause watcher says so (screen locked, idle on
// battery), and while a maximized or fullscreen window fills most of this screen.  Configured by the
// Animated Wallpaper app (src/model/desktops/kde.py), which writes Video, Paused and WatchPaused.
import QtQuick
import QtMultimedia
import org.kde.plasma.plasmoid
import org.kde.taskmanager as TaskManager

WallpaperItem {
    id: root

    readonly property string video: root.configuration.Video || ""
    readonly property bool userPaused: !!root.configuration.Paused
    readonly property bool watchPaused: !!root.configuration.WatchPaused
    property bool covered: false
    readonly property bool shouldPlay: video !== "" && !userPaused && !watchPaused && !covered

    // the windows of this desktop, to see whether one hides the wallpaper
    TaskManager.VirtualDesktopInfo { id: virtualDesktops }
    TaskManager.ActivityInfo { id: activities }
    TaskManager.TasksModel {
        id: tasks
        groupMode: TaskManager.TasksModel.GroupDisabled
        filterByVirtualDesktop: true
        filterByActivity: true
        filterMinimized: true
        virtualDesktop: virtualDesktops.currentDesktop
        activity: activities.currentActivity
        onCountChanged: check.restart()
        onDataChanged: check.restart()
    }
    Timer { id: check; interval: 200; onTriggered: root.covered = root.findCover() }
    Timer { interval: 2000; running: true; repeat: true; onTriggered: root.covered = root.findCover() }

    function findCover() {
        const origin = root.mapToGlobal(0, 0);
        const area = root.width * root.height;
        if (area <= 0)
            return false;
        for (let i = 0; i < tasks.count; i++) {
            const idx = tasks.index(i, 0);
            const big = tasks.data(idx, TaskManager.AbstractTasksModel.IsMaximized)
                     || tasks.data(idx, TaskManager.AbstractTasksModel.IsFullScreen);
            if (!big || tasks.data(idx, TaskManager.AbstractTasksModel.IsMinimized))
                continue;
            const g = tasks.data(idx, TaskManager.AbstractTasksModel.Geometry);
            const w = Math.min(g.x + g.width, origin.x + root.width) - Math.max(g.x, origin.x);
            const h = Math.min(g.y + g.height, origin.y + root.height) - Math.max(g.y, origin.y);
            if (w > 0 && h > 0 && w * h >= 0.5 * area)
                return true;
        }
        return false;
    }

    Rectangle { anchors.fill: parent; color: "black" }

    MediaPlayer {
        id: player
        source: root.video
        loops: MediaPlayer.Infinite
        videoOutput: output
        audioOutput: AudioOutput { muted: true }
        onSourceChanged: if (root.shouldPlay) play()
    }
    VideoOutput {
        id: output
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectCrop
    }

    onShouldPlayChanged: shouldPlay ? player.play() : player.pause()
    Component.onCompleted: if (shouldPlay) player.play()
}
