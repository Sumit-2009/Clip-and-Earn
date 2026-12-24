using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Text.RegularExpressions;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Timer = System.Windows.Forms.Timer;
using Map = System.Collections.Generic.Dictionary<string,object>;
[assembly:System.Reflection.AssemblyTitle("ClipScout AI")]
[assembly:System.Reflection.AssemblyVersion("1.0.0.0")]
[assembly:System.Reflection.AssemblyInformationalVersion("1.0.0-rc.1")]
class Preferences {
 public int x,y,w,h;
 public bool maximized, startup,agent,tray;
 public string close="ask";
}
partial class Desktop : Form {
 static readonly string root=AppDomain.CurrentDomain.BaseDirectory;
 static readonly bool qa=File.Exists(Path.Combine(root,"qa.install"));
 static readonly string home=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),qa?@"ClipForge-Sumit\QA Desktop टेस्ट":"ClipForge-Sumit");
 static readonly string logs=Path.Combine(home,"logs"), config=Path.Combine(home,"desktop.json");
 static readonly string name=@"Local\ClipScoutAI-v1"+(qa?"-QA":"");
 static readonly object logLock=new object();
 static readonly string[] args=Environment.GetCommandLineArgs();
 static EventWaitHandle signal;
 static JavaScriptSerializer Json { get{return new JavaScriptSerializer();} }
 readonly Stopwatch clock=Stopwatch.StartNew();
 Preferences pref=new Preferences();
 IntPtr group;
 WebView2 web;
 NotifyIcon tray;
 ToolStripMenuItem state;
 Timer timer=new Timer{Interval=2500};
 Label status=new Label{AutoSize=false,TextAlign=ContentAlignment.MiddleCenter,Height=115,Width=670,ForeColor=Color.Gainsboro};
 FlowLayoutPanel buttons=new FlowLayoutPanel{AutoSize=true,FlowDirection=FlowDirection.LeftToRight,WrapContents=false};
 Process py,node;
 int port;
 bool exiting,ready,polling,active,full,loading;
 string ui,api,exports;
 Rectangle normal;
 FormWindowState previous;
 static void Log(string text){
  if(String.IsNullOrWhiteSpace(text)) return;
  lock(logLock) try{
   var file=Path.Combine(logs,"desktop.log");
   if(File.Exists(file)&&new FileInfo(file).Length>2097152){
    File.Copy(file,file+".1",true);File.WriteAllText(file,"");
   }
   if(Regex.IsMatch(text,@"(?i)(authorization|api[_ -]?key|token|password|https?://[^\s]*\?|sk-[\w-]+)"))text="[sensitive line omitted]";
   File.AppendAllText(file,DateTime.Now.ToString("s")+" "+text+Environment.NewLine);
  }catch(IOException){}
 }
 [STAThread] static void Main(){
  Application.EnableVisualStyles();
  Application.SetCompatibleTextRenderingDefault(false);
  try{
   Directory.CreateDirectory(logs);
   bool first;
   using(var mutex=new Mutex(true,name,out first)){
    signal=new EventWaitHandle(false,EventResetMode.AutoReset,name+"-show");
    if(!first){signal.Set();return;}
    using(var app=new Desktop()){
     Application.ThreadException+=(s,e)=>app.Fail(e.Exception.Message);
     Application.Run(app);
    }
    GC.KeepAlive(mutex);
   }
  }catch(Exception ex){Log(ex.ToString());MessageBox.Show(ex.Message+"\nRun ClipScout AI Setup to repair the installation.","ClipScout AI");}
 }
 Desktop(){
  Text="ClipScout AI";BackColor=Color.FromArgb(15,15,21);ForeColor=Color.White;
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  Font=new Font("Segoe UI",10);AutoScaleMode=AutoScaleMode.Dpi;
  MinimumSize=new Size(650,500);Size=new Size(1230,810);StartPosition=FormStartPosition.CenterScreen;
  try{if(File.Exists(config))pref=Json.Deserialize<Preferences>(File.ReadAllText(config))??new Preferences();}
  catch(Exception){File.Copy(config,config+".invalid-"+DateTime.UtcNow.Ticks);Log("Invalid window preferences backed up");}
  pref.startup=HasLogin();
  if(!pref.startup)pref.agent=false;
  var bounds=new Rectangle(pref.x,pref.y,pref.w,pref.h);
  if(pref.w>=650&&pref.h>=500&&Screen.AllScreens.Any(s=>s.WorkingArea.Contains(new Point(pref.x+80,pref.y+15)))){
   StartPosition=FormStartPosition.Manual;Bounds=bounds;
  }
  if(pref.maximized)WindowState=FormWindowState.Maximized;
  var logo=new PictureBox{Size=new Size(68,68),SizeMode=PictureBoxSizeMode.Zoom,Image=new Icon(Icon,64,64).ToBitmap()};
  var title=new Label{AutoSize=true,Font=new Font("Segoe UI",22,FontStyle.Bold),Text=Text};
  Controls.AddRange(new Control[]{title,logo,status,buttons});
  Add("Retry",async()=>await Boot());Add("Repair application",Repair);Add("Open logs",()=>Folder(logs));Add("Exit",Quit);
  buttons.Visible=false;
  Layout+=(s,e)=>{
   logo.Location=new Point((ClientSize.Width-68)/2,ClientSize.Height/2-145);
   title.Location=new Point((ClientSize.Width-title.Width)/2,ClientSize.Height/2-64);
   status.Width=Math.Min(670,ClientSize.Width-40);status.Location=new Point((ClientSize.Width-status.Width)/2,ClientSize.Height/2-15);
   buttons.Location=new Point((ClientSize.Width-buttons.Width)/2,ClientSize.Height/2+109);
  };
  var menu=new ContextMenuStrip();
  state=new ToolStripMenuItem("Starting…"){Enabled=false};menu.Items.Add(state);
  menu.Items.Add("Open ClipScout AI",null,(s,e)=>Reveal());
  menu.Items.Add("Quick Clip",null,(s,e)=>Navigate("/"));
  menu.Items.Add("Open Automatic Agent",null,(s,e)=>Navigate("/agent"));
  foreach(var command in new[]{"Start","Pause","Resume","Stop"}){
   var action=command;
   menu.Items.Add(action+" Agent",null,async(s,e)=>await Agent(action.ToLowerInvariant()));
  }
  menu.Items.Add("Open Export Folder",null,(s,e)=>Folder(exports));
  menu.Items.Add("Settings",null,(s,e)=>Navigate("/settings"));
  menu.Items.Add(new ToolStripSeparator());menu.Items.Add("Exit Completely",null,(s,e)=>Quit());
  tray=new NotifyIcon{ContextMenuStrip=menu,Visible=true,Icon=Icon,Text=Text};
  tray.DoubleClick+=(s,e)=>Reveal();
  Resize+=(s,e)=>{if(ready&&pref.tray&&WindowState==FormWindowState.Minimized)Hide();};
  Shown+=async(s,e)=>{
   ThreadPool.RegisterWaitForSingleObject(signal,delegate{if(IsHandleCreated)BeginInvoke(new Action(Reveal));},null,-1,false);
   await Boot();
  };
  timer.Tick+=async(s,e)=>await Poll();
  FormClosing+=ClosingWindow;
  FormClosed+=(s,e)=>{timer.Stop();Save();tray.Visible=false;tray.Dispose();Stop();};
 }
 void Add(string text,Action action){
  var b=new Button{AutoSize=true,Text=text,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(62,46,99),Padding=new Padding(5)};
  b.Click+=(s,e)=>action();buttons.Controls.Add(b);
 }
 void Save(){
  if(!full){
   var r=WindowState==FormWindowState.Normal?Bounds:RestoreBounds;
   pref.x=r.X;pref.y=r.Y;pref.w=r.Width;pref.h=r.Height;pref.maximized=WindowState==FormWindowState.Maximized;
  }
  try{File.WriteAllText(config+".tmp",Json.Serialize(pref));if(File.Exists(config))File.Replace(config+".tmp",config,null);else File.Move(config+".tmp",config);}
  catch(Exception ex){Log(ex.Message);}
 }
 void Reveal(){Show();if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;Activate();}
 void Navigate(string target){Reveal();if(ready)web.CoreWebView2.Navigate(ui+target);}
 void Folder(string path){
  if(String.IsNullOrEmpty(path))return;
  try{Directory.CreateDirectory(path);Process.Start("explorer.exe","\""+path+"\"");}catch(Exception e){MessageBox.Show(e.Message,Text);}
 }
 void ClosingWindow(object sender,FormClosingEventArgs e){
  if(!exiting&&e.CloseReason==CloseReason.UserClosing&&ready){
   try{var s=Json.Deserialize<Map>(Http(api+"/studio/status"));active=(bool)s["busy"]||(string)s["state"]=="running";}catch{active=true;}
   if(active){
    var answer=pref.close=="ask"?MessageBox.Show(this,"Processing or the agent is active.\n\nYes   •   Continue in tray\nNo    •   Stop and exit\nCancel   •   Keep this window open\n\nRemember a choice under Settings → Windows startup & tray.",Text,MessageBoxButtons.YesNoCancel):pref.close=="hide"?DialogResult.Yes:DialogResult.No;
    if(answer!=DialogResult.No){e.Cancel=true;if(answer==DialogResult.Yes)Hide();return;}
   }
  }
  exiting=true;
 }
 void Quit(){exiting=true;Close();}
 void Stop(){
  ready=false;timer.Stop();
  if(group!=IntPtr.Zero){CloseHandle(group);group=IntPtr.Zero;}
  foreach(Process child in new[]{py,node})if(child!=null)child.Dispose();
  py=node=null;
  if(web!=null){Controls.Remove(web);web.Dispose();web=null;}
 }
 void Fail(string why){
  if(exiting)return;
  Stop();loading=false;Log(why);status.Text=why.Length>430?why.Substring(0,430):why;
  state.Text="Startup issue";buttons.Visible=true;Reveal();
 }
 static string Http(string url,string body=null){
  var req=(HttpWebRequest)WebRequest.Create(url);req.Proxy=null;req.Timeout=1800;req.ReadWriteTimeout=2000;req.AllowAutoRedirect=false;
  if(body!=null){
   req.Method="POST";req.ContentType="application/json";
   using(var w=new StreamWriter(req.GetRequestStream()))w.Write(body);
  }
  using(var resp=req.GetResponse())using(var reader=new StreamReader(resp.GetResponseStream()))return reader.ReadToEnd();
 }
 async Task Agent(string action){
  if(!ready){Reveal();return;}
  try{await Task.Run(()=>Http(api+"/studio/agent",Json.Serialize(new{action=action})));await Poll();}
  catch(Exception e){MessageBox.Show(e.Message,Text);}
 }
 async Task Poll(){
  if(!ready||polling)return;
  polling=true;
  try{
   if(py.HasExited||node.HasExited){Fail("A local service stopped unexpectedly. Open logs for details.");return;}
   var s=Json.Deserialize<Map>(await Task.Run(()=>Http(api+"/studio/status")));
   active=(bool)s["busy"]||(string)s["state"]=="running";
   exports=(string)((Map)s["preferences"])["output"];
   state.Text=((bool)s["busy"]?"Processing":"Ready")+" • Agent "+s["state"];
   tray.Text="ClipScout AI • "+state.Text;
   if(Visible&&WindowState!=FormWindowState.Minimized&&(qa||args.Contains("--capture"))&&File.Exists(Path.Combine(home,"capture.request"))){
    File.Delete(Path.Combine(home,"capture.request"));
    using(var f=File.Create(Path.Combine(home,"window.png")))await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
   }
  }catch(Exception ex){Log(ex.Message);state.Text="Reconnecting";}finally{polling=false;}
 }
}
