using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Map = System.Collections.Generic.Dictionary<string,object>;

partial class Desktop {
 [DllImport("kernel32.dll")] static extern IntPtr CreateJobObject(IntPtr sa,string n);
 [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job,int type,byte[] data,int size);
 [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job,IntPtr process);
 [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
 static bool Free(int p){
  var listener=new TcpListener(IPAddress.Loopback,p);
  try{listener.Start();return true;}catch(SocketException){return false;}finally{listener.Stop();}
 }
 Process StartChild(string exe,string arguments,string cwd){
  var s=new ProcessStartInfo(Path.Combine(root,exe),arguments){
   WorkingDirectory=Path.Combine(root,cwd),UseShellExecute=false,CreateNoWindow=true,
   RedirectStandardError=true,RedirectStandardOutput=true
  };
  var env=s.EnvironmentVariables;
  foreach(string k in new[]{"PYTHONHOME","PYTHONPATH","NODE_OPTIONS","NODE_PATH","VIRTUAL_ENV","CLIPFORGE_TEST","CLIPSCOUT_OPTIONS","CLIPSCOUT_RUN","CLIPSCOUT_RESUME"})env.Remove(k);
  env["PATH"]=Path.Combine(root,"bin")+";"+Environment.SystemDirectory+";"+Environment.GetFolderPath(Environment.SpecialFolder.Windows)+";"+Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0");
  env["CLIPSCOUT_HOME"]=home;env["CLIPSCOUT_DESKTOP"]="1";env["CLIPFORGE_DATA_DIR"]=Path.Combine(home,"data");
  env["CLIPSCOUT_LOGIN_AGENT"]=args.Contains("--login")&&pref.startup&&pref.agent?"1":"0";
  env["CLIPSCOUT_VIDEOS"]=qa?Path.Combine(home,"Videos"):Environment.GetFolderPath(Environment.SpecialFolder.MyVideos);
  env["CLIPSCOUT_SPEECH"]=Path.Combine(root,@"speech\small");env["CLIPSCOUT_LLAMA"]=Path.Combine(root,@"llama\llama-server.exe");
  env["CLIPFORGE_API_PORT"]=(port+5000).ToString();env["CLIPFORGE_UI_PORT"]=env["PORT"]=port.ToString();
  env["HOSTNAME"]="127.0.0.1";env["NODE_ENV"]="production";env["NEXT_TELEMETRY_DISABLED"]="1";
  var child=Process.Start(s);
  if(!AssignProcessToJobObject(group,child.Handle)){child.Kill();throw new System.ComponentModel.Win32Exception();}
  child.OutputDataReceived+=(a,b)=>Log(b.Data);child.ErrorDataReceived+=(a,b)=>Log(b.Data);
  child.BeginOutputReadLine();child.BeginErrorReadLine();
  return child;
 }
 async Task WaitFor(Process child,string url){
  var deadline=DateTime.UtcNow.AddSeconds(60);
  while(DateTime.UtcNow<deadline){
   if(exiting||child.HasExited)throw new Exception("Service stopped while opening "+url+". Check logs, close any older ClipScout window, then retry.");
   if(await Task.Run(()=>{try{return Http(url).Length>0;}catch(WebException){return false;}}))return;
   await Task.Delay(220);
  }
  throw new TimeoutException("No response from "+url+". Check logs and retry.");
 }
 async Task Boot(){
  if(loading||exiting)return;
  loading=true;buttons.Visible=false;
  try{
   status.Text="Checking application files…";
   foreach(string f in new[]{@"bin\ffmpeg.exe",@"bin\ffprobe.exe",@"python\python.exe",@"bin\node.exe",@"ui\server.js",@"speech\small\model.bin",@"backend\run.py",@"scripts\autoclip.py"}){
    if(!File.Exists(Path.Combine(root,f)))throw new IOException("Missing "+f+". Please repair your installation.");
   }
   port=Enumerable.Range(3000,200).First(p=>Free(p)&&Free(p+5000));
   ui="http://127.0.0.1:"+port;api="http://127.0.0.1:"+(port+5000)+"/api";
   group=CreateJobObject(IntPtr.Zero,null);
   byte[] info=new byte[144];info[17]=32; // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
   if(group==IntPtr.Zero||!SetInformationJobObject(group,9,info,info.Length))throw new Exception("Cannot create a private Windows process group.");
   status.Text="Starting local services and opening your database…";
   py=StartChild(@"python\python.exe","-I -B -X utf8 -u run.py","backend");
   node=StartChild(@"bin\node.exe","server.js","ui");
   Log("Started API "+py.Id+", UI "+node.Id+" at "+ui);
   var check=Task.WhenAll(WaitFor(py,api+"/health"),WaitFor(node,ui+"/"));
   web=new WebView2{Dock=DockStyle.Fill,Visible=false,DefaultBackgroundColor=BackColor};
   Controls.Add(web);
   var options=new CoreWebView2EnvironmentOptions("--disable-background-networking");
   var init=CoreWebView2Environment.CreateAsync(null,Path.Combine(home,"WebView"),options);
   if(await Task.WhenAny(init,Task.Delay(35000))!=init)throw new TimeoutException("No response from WebView2. Repair the Microsoft runtime.");
   var browser=await init;
   await web.EnsureCoreWebView2Async(browser);
   var core=web.CoreWebView2;
   core.Settings.AreDevToolsEnabled=false;core.Settings.IsPasswordAutosaveEnabled=false;core.Settings.IsGeneralAutofillEnabled=false;
   core.Settings.AreDefaultContextMenusEnabled=false;
   core.NavigationStarting+=(s,e)=>{
    bool download=e.Uri.StartsWith(api+"/autopilot/",StringComparison.Ordinal)&&(e.Uri.Contains("/archive")||e.Uri.Contains("download=true"));
    if(!e.Uri.StartsWith(ui+"/",StringComparison.Ordinal)&&!download)e.Cancel=true;
   };
   core.NewWindowRequested+=(s,e)=>{e.Handled=true;};
   core.WebMessageReceived+=Receive;
   core.ProcessFailed+=(s,e)=>BeginInvoke(new Action(()=>Fail("Desktop view stopped. "+e.ProcessFailedKind)));
   core.ContainsFullScreenElementChanged+=(s,e)=>Fullscreen(core.ContainsFullScreenElement);
   web.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.F11){e.Handled=true;Fullscreen(!full);}};
   status.Text="Connecting to the local workspace…";
   await check;
   if(exiting)return;
   status.Text="Loading dashboard…";
   var loaded=new TaskCompletionSource<bool>();
   core.NavigationCompleted+=(s,e)=>loaded.TrySetResult(e.IsSuccess);
   core.Navigate(ui+"/");
   if(await Task.WhenAny(loaded.Task,Task.Delay(30000))!=loaded.Task||!loaded.Task.Result)throw new Exception("Dashboard could not be loaded. Retry or repair.");
   web.Visible=true;web.BringToFront();web.Focus();ready=true;loading=false;
   Log("Dashboard ready in "+clock.ElapsedMilliseconds+" ms");
   File.WriteAllText(Path.Combine(home,"desktop-service.json"),Json.Serialize(new{api=port+5000,ui=port,ms=clock.ElapsedMilliseconds,backend=py.Id,frontend=node.Id}));
   timer.Start();await Poll();
  }catch(Exception ex){Fail(ex.GetBaseException().Message);}
 }
 void Fullscreen(bool on){
  if(full==on)return;
  full=on;
  if(on){
   previous=WindowState;normal=WindowState==FormWindowState.Normal?Bounds:RestoreBounds;
   WindowState=FormWindowState.Normal;FormBorderStyle=FormBorderStyle.None;Bounds=Screen.FromControl(this).Bounds;
  }else{FormBorderStyle=FormBorderStyle.Sizable;Bounds=normal;WindowState=previous;}
 }
 const string RunKey=@"Software\Microsoft\Windows\CurrentVersion\Run";
 string loginCommand {get{return "\""+Application.ExecutablePath+"\" --login";}}
 bool HasLogin(){
  using(var run=Registry.CurrentUser.OpenSubKey(RunKey))return !qa&&run!=null&&(string)run.GetValue("ClipScout AI")==loginCommand;
 }
 void Receive(object sender,CoreWebView2WebMessageReceivedEventArgs e){
  if(!e.Source.StartsWith(ui+"/settings",StringComparison.Ordinal))return;
  try{
   var m=Json.Deserialize<Map>(e.WebMessageAsJson);
   switch((string)m["action"]){
    case "exports":Folder(exports);break;
    case "storage":Folder(Path.Combine(home,"data"));break;
    case "logs":Folder(logs);break;
    case "repair":Repair();break;
    case "tray":pref.tray=(bool)m["value"];break;
    case "close":if(new[]{"hide","exit","ask"}.Contains((string)m["value"]))pref.close=(string)m["value"];break;
    case "startup":
     if(qa)throw new Exception("Login changes disabled for QA.");
     bool enabled=(bool)m["value"];
     if(MessageBox.Show("Change launch at Windows login to "+(enabled?"ON":"OFF")+"?",Text,MessageBoxButtons.YesNo)==DialogResult.Yes){
      using(var run=Registry.CurrentUser.CreateSubKey(RunKey)){
       if(enabled)run.SetValue(Text,loginCommand);
       else if(HasLogin())run.DeleteValue(Text,false);
      }
      pref.startup=HasLogin();if(!pref.startup)pref.agent=false;
     }
     break;
    case "agent":pref.agent=pref.startup&&(bool)m["value"];break;
   }
   Save();web.CoreWebView2.PostWebMessageAsJson(Json.Serialize(new{prefs=pref}));
  }catch(Exception ex){MessageBox.Show(ex.Message,Text);}
 }
 async void Repair(){
  string record=Path.Combine(root,"setup.path");
  if(!File.Exists(record)){MessageBox.Show("Run the original Setup to repair. For portable, extract a clean copy. Your projects are separate.",Text);return;}
  string[] lines=File.ReadAllLines(record);
  if(lines.Length!=2||!File.Exists(lines[0])){MessageBox.Show("Open your original ClipScout AI Setup to repair. Your project data is kept separately.",Text);return;}
  if(MessageBox.Show("Verify and reopen the original installer? Processing will stop. Projects and exports are kept.",Text,MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
  try{
   status.Text="Checking setup integrity…";
   await Task.Run(()=>{
    using(var f=File.OpenRead(lines[0]))
    using(var hash=System.Security.Cryptography.SHA256.Create()){
     if(BitConverter.ToString(hash.ComputeHash(f))!=lines[1])throw new IOException("Setup changed. Run a trusted installer manually.");
    }
   });
   Process.Start(lines[0],(qa?"--qa ":"")+"--repair");Quit();
  }catch(Exception e){MessageBox.Show(e.Message,Text);}
 }
}
