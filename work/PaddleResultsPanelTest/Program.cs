using System;
using System.Linq;
using System.Windows;

static class Program
{
    [STAThread]
    static int Main()
    {
        int failed = 0;
        void Check(bool ok, string name) { Console.WriteLine((ok ? "PASS: " : "FAIL: ") + name); if (!ok) failed++; }

        var t = Type.GetType("Moss.Native.PaddleVlWorkspaceView, Moss.Native");
        Check(t != null, "PaddleVlWorkspaceView type found");
        if (t == null) { Console.WriteLine(failed == 0 ? "PASS" : $"FAIL {failed}"); return failed == 0 ? 0 : 1; }

        var fields = t.GetFields(System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic);
        var names = fields.Select(f => f.Name).ToHashSet();
        // tabs
        Check(names.Contains("_resultMode"), "tabs field _resultMode present");
        // search
        Check(names.Contains("_searchBox"), "search box field present");
        Check(names.Contains("_searchNextBtn"), "search next button present");
        Check(names.Contains("_searchPrevBtn"), "search prev button present");
        Check(names.Contains("_searchCount"), "search count present");
        // copy/export
        Check(names.Contains("_copyMenuBtn"), "copy menu button present");
        Check(names.Contains("_copyPageBtn"), "copy page button present");
        Check(names.Contains("_exportMenuBtn"), "export menu button present");
        // jump + clear + checkbox
        Check(names.Contains("_jumpToPageBtn"), "jump to page button present");
        Check(names.Contains("_clearTextBtn"), "clear text button present");
        Check(names.Contains("_copyWithNumbers"), "page numbers checkbox present");
        // maximize + engine label + progress
        Check(names.Contains("_maximizeEditorBtn"), "maximize editor button present");
        Check(names.Contains("_resultEngineLabel"), "engine label present");
        Check(names.Contains("_extractionProgress"), "extraction progress present");
        Check(names.Contains("_progressLabel"), "progress label present");

        // public properties
        var props = t.GetProperties().Select(p => p.Name).ToHashSet();
        Check(props.Contains("OcrOutput"), "OcrOutput property present");
        Check(props.Contains("ResultMode"), "ResultMode property present");
        Check(props.Contains("SearchBox"), "SearchBox property present");

        Console.WriteLine(failed == 0 ? "PASS: paddle results panel controls" : $"FAIL: {failed} checks");
        return failed == 0 ? 0 : 1;
    }
}