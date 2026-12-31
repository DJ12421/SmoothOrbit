using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using WinOrbit.Design;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Windows.Threading;
using WinOrbit.Core;

namespace WinOrbit;

internal static class SmoothOrbitBridge
{
    internal record Row(string id, string title, long start, long end, bool all_day, int rev);
    internal record Edit(string id, [property: JsonPropertyName("base")] int Base, Row? value);
    internal record Batch(string receipt, Dictionary<string, Row> submitted, List<Edit> edits);
    private static readonly string Dir = Environment.GetEnvironmentVariable("SMOOTHORBIT_HOME")
        ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SmoothOrbit");
    private static readonly DateTime Epoch = new(1970, 1, 1);
    private static string Key(CalendarEvent ev) => ev.CalendarSyncId ?? Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes("WinOrbit/" + ev.Id))).ToLowerInvariant();
    private static string FileAt(string name) => Path.Combine(Dir, name);
    private static T Read<T>(string name) => JsonSerializer.Deserialize<T>(File.ReadAllText(FileAt(name)))!;
    private static void Write(string name, object value)
    {
        var temp = FileAt(name + ".tmp");
        File.WriteAllText(temp, JsonSerializer.Serialize(value));
        File.Move(temp, FileAt(name), true);
    }
    internal static void EditEvent(CalendarEvent ev)
    {
        var id = Key(ev);
        var baseline = JsonSerializer.Deserialize<Dictionary<string, Row>>(Hub.Store.Data.CalendarSyncState ?? "{}")!;
        if (!baseline.TryGetValue(id, out var row))
        {
            Dialogs.Message("Edit calendar event", "This event is still syncing. Try again in a moment.");
            return;
        }
        var dialog = new Dialogs.DialogWindow("Edit calendar event", 420);
        TextBox AddField(string label, string value)
        {
            var caption = Ui.Text(label, "Text.Muted");
            dialog.Body.Children.Add(caption);
            var field = new TextBox { Text = value, Margin = new Thickness(0, 3, 0, 10) };
            System.Windows.Automation.AutomationProperties.SetLabeledBy(field, caption);
            dialog.Body.Children.Add(field);
            return field;
        }
        const string dateFormat = "yyyy-MM-dd";
        const string timeFormat = "yyyy-MM-dd HH:mm:ss";
        var format = row.all_day ? dateFormat : timeFormat;
        var title = AddField("Title", ev.Title);
        var start = AddField("Start (IST)", Epoch.AddSeconds(row.start).ToString(format, CultureInfo.InvariantCulture));
        var end = AddField("End (IST)", Epoch.AddSeconds(row.end).ToString(format, CultureInfo.InvariantCulture));
        var help = Ui.Text("Use YYYY-MM-DD for all-day events, with an exclusive end date. Add HH:MM for timed events.", "Text.Caption");
        help.TextWrapping = TextWrapping.Wrap;
        dialog.Body.Children.Add(help);
        var error = Ui.Text("", "Text.Muted");
        error.TextWrapping = TextWrapping.Wrap;
        dialog.Body.Children.Add(error);

        void Queue(Row? value)
        {
            try
            {
                Write(Guid.NewGuid().ToString("N") + ".delta", new Edit(id, row.rev, value));
                dialog.DialogResult = true;
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                error.Text = "Could not queue the change. Try again.";
            }
        }
        var delete = new Button { Content = "Delete", Margin = new Thickness(0, 0, 8, 0) };
        dialog.Buttons.Children.Add(delete);
        delete.Click += (_, _) =>
        {
            if (Dialogs.Confirm("Delete calendar event", "Delete this event from the synced calendars?", "Delete", defaultCancel: true))
                Queue(null);
        };
        dialog.AddButton("Cancel", false);
        var save = new Button { Content = "Save", IsDefault = true, MinWidth = 92, Margin = new Thickness(8, 0, 0, 0) };
        save.SetResourceReference(FrameworkElement.StyleProperty, "Button.Accent");
        dialog.Buttons.Children.Add(save);
        save.Click += (_, _) =>
        {
            var name = title.Text.Trim();
            if (name.Length == 0)
            {
                error.Text = "Enter an event title.";
                return;
            }
            var from = start.Text.Trim();
            var until = end.Text.Trim();
            var allDay = from.Length == 10 && until.Length == 10;
            string[] formats = allDay ? [dateFormat] : ["yyyy-MM-dd HH:mm", timeFormat];
            if (!DateTime.TryParseExact(from, formats, CultureInfo.InvariantCulture, DateTimeStyles.None, out var begins)
                || !DateTime.TryParseExact(until, formats, CultureInfo.InvariantCulture, DateTimeStyles.None, out var ends)
                || ends <= begins)
            {
                error.Text = "Enter matching date or date and time formats. End must follow start.";
                return;
            }
            Queue(row with { title = name, start = (long)(begins - Epoch).TotalSeconds,
                end = (long)(ends - Epoch).TotalSeconds, all_day = allDay });
        };
        dialog.Loaded += (_, _) => { title.Focus(); title.SelectAll(); };
        dialog.ShowDialog();
    }

    internal static void Start()
    {
        if (Hub.Store.OpenedOlderCopy) return;
        Directory.CreateDirectory(Dir);
        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
        timer.Tick += (_, _) => {
            try { Refresh(); }
            catch (Exception e) { Log.Warn("SmoothOrbit: " + e.GetType().Name); }
        };
        timer.Start();
    }
    private static void Refresh()
    {
        var data = Hub.Store.Data;
        var state = data.CalendarSyncState;
        var baseline = JsonSerializer.Deserialize<Dictionary<string,Row>>(state ?? "{}")!;
        if (File.Exists(FileAt("win.pending")))
        {
            var pending = Read<Batch>("win.pending");
            if (!File.Exists(FileAt("win.ack")) || Read<string>("win.ack") != pending.receipt) return;
            baseline = pending.submitted;
            data.CalendarSyncState = JsonSerializer.Serialize(baseline);
            Hub.Store.SaveData();
            if (!Hub.Store.TryFlush()) return;
            File.Delete(FileAt("win.pending"));
        }
        var native = data.Events.Where(e => e.Source is null).ToDictionary(Key);
        var current = new Dictionary<string, Row>();
        var edits = new List<Edit>();
        foreach (var (id, ev) in native)
        {
            baseline.TryGetValue(id, out var old);
            var start = (long)(ev.Date.Date.Add(ev.Time ?? TimeSpan.Zero) - Epoch).TotalSeconds;
            bool day = ev.Time is null;
            var length = old?.all_day == day ? old.end - old.start : day ? 86400 : 3600;
            var row = new Row(id, ev.Title, start, start + length, day, old?.rev ?? 0);
            current[id] = row;
            if (row != old) edits.Add(new(id, row.rev, row));
        }
        foreach (var (id, row) in baseline)
            if (!native.ContainsKey(id)) edits.Add(new(id, row.rev, null));
        if (edits.Count > 0)
        {
            Write("win.pending", new Batch(Guid.NewGuid().ToString("N"), current, edits));
            return;
        }
        if (!File.Exists(FileAt("events.json"))) return;
        var rows = Read<List<Row>>("events.json").ToDictionary(r => r.id);
        if (rows.Count == baseline.Count && rows.All(p => baseline.GetValueOrDefault(p.Key) == p.Value)) return;
        foreach (var (id, ev) in native)
            if (!rows.ContainsKey(id)) data.Events.Remove(ev);
        foreach (var (id, row) in rows)
        {
            if (!native.TryGetValue(id, out var ev))
            {
                ev = new CalendarEvent { CalendarSyncId = id };
                data.Events.Add(ev);
            }
            var date = Epoch.AddSeconds(row.start);
            ev.Title = row.title;
            ev.Date = date.Date;
            ev.Time = row.all_day ? null : date.TimeOfDay;
        }
        data.CalendarSyncState = JsonSerializer.Serialize(rows);
        Hub.Store.SaveData();
        Hub.Island.RefreshCalendar();
    }
}
