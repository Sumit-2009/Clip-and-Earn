using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;

// IShellLinkW keeps the full Unicode path, including redirected Desktop folders.
static class Shortcuts {
 [ComImport,Guid("00021401-0000-0000-C000-000000000046")]
 class ShellLink {}
 [ComImport,Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
 interface ILink {
   void GetPath([Out,MarshalAs(UnmanagedType.LPWStr)]StringBuilder path,int count,IntPtr data,uint flags);
   void GetIDList(out IntPtr list);
   void SetIDList(IntPtr list);
   void GetDescription(IntPtr text,int count);
   void SetDescription([MarshalAs(UnmanagedType.LPWStr)]string value);
   void GetWorkingDirectory(IntPtr text,int count);
   void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)]string value);
   void GetArguments(IntPtr text,int count);
   void SetArguments([MarshalAs(UnmanagedType.LPWStr)]string value);
   void GetHotkey(out short key);
   void SetHotkey(short key);
   void GetShowCmd(out int cmd);
   void SetShowCmd(int cmd);
   void GetIconLocation(IntPtr text,int count,out int icon);
   void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)]string file,int icon);
   void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)]string path,uint reserved);
   void Resolve(IntPtr hwnd,uint flags);
   void SetPath([MarshalAs(UnmanagedType.LPWStr)]string path);
 }
 public static string Target(string link){
  var obj=(ILink)new ShellLink();
  try{
   ((IPersistFile)obj).Load(link,0);
   var result=new StringBuilder(32768);
   obj.GetPath(result,result.Capacity,IntPtr.Zero,4);
   return result.ToString();
  }finally{Marshal.FinalReleaseComObject(obj);}
 }
 public static void Create(string link,string path,string name){
  var obj=(ILink)new ShellLink();
  try{
   obj.SetPath(path);obj.SetWorkingDirectory(Path.GetDirectoryName(path));obj.SetDescription(name);
   obj.SetIconLocation(path,0);((IPersistFile)obj).Save(link,true);
  }finally{Marshal.FinalReleaseComObject(obj);}
 }
}
