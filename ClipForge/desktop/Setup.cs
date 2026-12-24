using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Security.Cryptography;
using System.IO.Compression;
using System.Windows.Forms;
using Microsoft.Win32;
using System.Collections.Generic;
[assembly:System.Reflection.AssemblyVersion("1.0.0.0")]
[assembly:System.Reflection.AssemblyInformationalVersion("1.0.0-rc.1")]
class Setup : Form {
 static string[] args=Environment.GetCommandLineArgs();
 static bool qa=args.Contains("--qa")||File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"qa.install"));
 static bool automated=args.Contains("--install")||args.Contains("--remove");
 static string label=qa?"ClipScout AI QA टेस्ट":"ClipScout AI";
 static string parent=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs");
 static string dest=Path.Combine(parent,label);
 static string app=Path.Combine(dest,"ClipScoutAI.exe");
 static string entry=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ClipScoutAI"+(qa?"-QA":"");
 static string[] links=new[]{Environment.SpecialFolder.DesktopDirectory,Environment.SpecialFolder.Programs}.Select(folder=>Path.Combine(Environment.GetFolderPath(folder),label+".lnk")).ToArray();
 static string log=Path.Combine(Path.GetTempPath(),"ClipScoutSetup"+(qa?"QA":"")+".log");
 static string installId="ClipScoutAI/1/x64";
 static string original=Application.ExecutablePath;
 static string Q(string s){return "\""+s+"\"";}
 static string Sum(string f){
  using(var hash=SHA256.Create())using(var input=File.OpenRead(f))return BitConverter.ToString(hash.ComputeHash(input));
 }
 static void TraceStep(string text){File.AppendAllText(log,DateTime.Now.ToString("s")+" "+text+Environment.NewLine);}
 Label status=new Label{Width=510,Height=95,Top=132,Left=34,ForeColor=Color.Gainsboro};
 ProgressBar progress=new ProgressBar{Top=235,Left=34,Width=495,Height=8};
 Button go=new Button{Width=188,Height=42,Top=280,Left=342,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(116,69,218)};
 CheckBox launch=new CheckBox{AutoSize=true,Left=34,Top=291,Checked=true,Text="Launch after installation"};
 bool running;
 [STAThread] static int Main(){
  Application.EnableVisualStyles();
  try{
#if REMOVE
   if(!args.Contains("--worker")){
    if(!String.Equals(original,Path.Combine(dest,"Uninstall.exe"),StringComparison.OrdinalIgnoreCase))
     throw new IOException("Portable builds do not register an installation. Keep your local application data.");
    if(!automated&&MessageBox.Show("Remove ClipScout AI? Projects, settings, downloaded models and exports will be kept.",label,MessageBoxButtons.YesNo)!=DialogResult.Yes)return 0;
    var copy=Path.Combine(Path.GetTempPath(),"ClipScoutRemove-"+Guid.NewGuid()+".exe");
    File.Copy(original,copy);
    Process.Start(copy,"--worker "+Process.GetCurrentProcess().Id+(qa?" --qa":"")+(automated?" --remove":""));
    return 0;
   }
   try{Process.GetProcessById(int.Parse(args[Array.IndexOf(args,"--worker")+1])).WaitForExit(8000);}catch(ArgumentException){}
#endif
   bool first;
   using(var guard=new Mutex(true,@"Local\ClipScout-setup"+(qa?"-QA":""),out first)){
    if(!first)throw new IOException("Another installation is running.");
    var form=new Setup();Application.Run(form);
    GC.KeepAlive(guard);
   }
   return Environment.ExitCode;
  }catch(Exception ex){TraceStep(ex.Message);if(!automated)MessageBox.Show(ex.Message,label);return 1;}
 }
 Setup(){
  Icon=Icon.ExtractAssociatedIcon(original);Text=label+" Setup";
  Font=new Font("Segoe UI",10);ClientSize=new Size(570,356);AutoScaleMode=AutoScaleMode.Dpi;
  FormBorderStyle=FormBorderStyle.FixedDialog;StartPosition=FormStartPosition.CenterScreen;MaximizeBox=false;
  BackColor=Color.FromArgb(18,18,26);ForeColor=Color.White;
  Controls.Add(new PictureBox{Image=new Icon(Icon,64,64).ToBitmap(),Left=34,Top=34,Width=64,Height=64});
  Controls.Add(new Label{Left=113,Top=33,Text="ClipScout AI",AutoSize=true,Font=new Font("Segoe UI",20,FontStyle.Bold)});
  Controls.Add(new Label{Left=117,Top=77,AutoSize=true,Text="1.0.0 RC 1     /     Windows x64     /     Unsigned",ForeColor=Color.FromArgb(185,152,255)});
  Controls.AddRange(new Control[]{status,progress,go,launch});
  status.Text="Install for this Windows account. Includes local speech recognition, video tools and the desktop runtime. Allow 5 GB free space.\n\n"+dest;
  go.Text=Directory.Exists(dest)?"Update / repair":"Install";
#if REMOVE
  launch.Visible=false;go.Text="Uninstall";
#endif
  go.Click+=async(s,e)=>await Begin();
  FormClosing+=(s,e)=>e.Cancel=running;
  Shown+=async(s,e)=>{
#if REMOVE
   await Begin();
#else
   if(automated)await Begin();
#endif
  };
 }
 void Report(string info,int pct){
  BeginInvoke(new Action(()=>{status.Text=info;progress.Value=pct;}));
 }
 async Task Begin(){
  go.Enabled=false;launch.Enabled=false;running=true;
  try{
   await Task.Run(()=>{
    Mutex existing;
    if(Mutex.TryOpenExisting(@"Local\ClipScoutAI-v1"+(qa?"-QA":""),out existing)){
     existing.Dispose();throw new IOException("Use Exit Completely in the tray, then retry.");
    }
    if(Directory.Exists(dest)&&(!File.Exists(Path.Combine(dest,".clipscout"))||File.ReadAllText(Path.Combine(dest,".clipscout"))!=installId||Reparse(dest)))
     throw new IOException("Unrecognized folder. Setup will not change it.\n"+dest);
#if REMOVE
    Report("Removing application files only…",25);
    if(!Directory.Exists(dest))return;
    foreach(string l in links)if(File.Exists(l)&&Shortcuts.Target(l)==app)File.Delete(l);
    using(var run=Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run",true))
     if(run!=null&&(string)run.GetValue("ClipScout AI")==Q(app)+" --login")run.DeleteValue("ClipScout AI",false);
    Clean(dest);
    Registry.CurrentUser.DeleteSubKeyTree(entry,false);
    TraceStep("Removed. User data retained.");
#else
    Install();
#endif
   });
   running=false;Environment.ExitCode=0;
#if REMOVE
   if(!automated)MessageBox.Show("ClipScout AI removed. Your data is preserved.",label);
#else
   if(!automated&&launch.Checked)Process.Start(app);
#endif
   Close();
  }catch(Exception ex){
   TraceStep(ex.ToString());status.Text=ex.Message;go.Text="Retry";go.Enabled=launch.Enabled=true;running=false;
   if(automated){Environment.ExitCode=1;Close();}
  }
 }
 static bool Reparse(string path){return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0;}
 static string Safe(string dir,string name){
  string root=Path.GetFullPath(dir).TrimEnd('\\')+"\\";
  string full=Path.GetFullPath(Path.Combine(dir,name));
  if(!full.StartsWith(root,StringComparison.OrdinalIgnoreCase)||name.Contains(":")||name.Contains("..")||Path.IsPathRooted(name))throw new IOException("Invalid package path");
  for(string path=Path.GetDirectoryName(full);path.Length>=root.Length;path=Path.GetDirectoryName(path))
   if(Directory.Exists(path)&&Reparse(path))throw new IOException("Linked folders are not supported.");
  return full;
 }
 static void Clean(string dir){
  if(!Directory.Exists(dir)||Reparse(dir)||Path.GetDirectoryName(dir)!=parent||!(dir==dest||dir.StartsWith(dest+".old-")||dir.StartsWith(dest+".stage-")))throw new IOException("Unexpected location");
  string index=Path.Combine(dir,"integrity.tsv");
  if(!File.Exists(index))return;
  var dirs=new HashSet<string>();
  foreach(string row in File.ReadLines(index)){
   var part=row.Split('\t');var file=Safe(dir,part[1]);
   if(File.Exists(file)&&!Reparse(file)&&Sum(file).Replace("-","").ToLowerInvariant()==part[0])File.Delete(file);
   for(var d=Path.GetDirectoryName(file);d.Length>dir.Length;d=Path.GetDirectoryName(d))dirs.Add(d);
  }
  foreach(var d in dirs.OrderByDescending(x=>x.Length))if(Directory.Exists(d)&&!Directory.EnumerateFileSystemEntries(d).Any())Directory.Delete(d);
  foreach(string f in new[]{"integrity.tsv","setup.path","qa.install",".clipscout"})File.Delete(Path.Combine(dir,f));
  if(!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir);
 }
#if !REMOVE
 void Install(){
  if(!Environment.Is64BitOperatingSystem)throw new IOException("Windows x64 required.");
  if(new DriveInfo(Path.GetPathRoot(parent)).AvailableFreeSpace<5000000000L)throw new IOException("Free 5 GB before installing.");
  Directory.CreateDirectory(parent);
  string stage=dest+".stage-"+Guid.NewGuid(),old=dest+".old-"+Guid.NewGuid();
  string zip=Path.Combine(parent,"ClipScout-"+Guid.NewGuid()+".zip");
  try{
   Report("Verifying the installation package…",2);
   using(var stream=File.OpenRead(original))
   using(var reader=new BinaryReader(stream))
   using(var temp=new FileStream(zip,FileMode.CreateNew,FileAccess.Write)){
    stream.Seek(-8,SeekOrigin.End);
    long n=reader.ReadInt64();stream.Seek(-8-n,SeekOrigin.End);
    var bytes=new byte[1048576];
    while(n>0){int got=stream.Read(bytes,0,(int)Math.Min(n,bytes.Length));if(got==0)throw new EndOfStreamException();temp.Write(bytes,0,got);n-=got;}
   }
   if(Sum(zip).Replace("-","").ToLowerInvariant()!=Payload.Hash)throw new IOException("Package integrity check failed. Obtain a clean installer.");
   Directory.CreateDirectory(stage);
   using(var archive=ZipFile.OpenRead(zip)){
    long total=archive.Entries.Sum(e=>e.Length),done=0;int prev=0;
    foreach(var f in archive.Entries){
     string target=Safe(stage,f.FullName);
     Directory.CreateDirectory(Path.GetDirectoryName(target));
     f.ExtractToFile(target);
     done+=f.Length;
     int value=(int)(75*done/total);
     if(value!=prev){Report("Installing local components…",10+value);prev=value;}
    }
   }
   Report("Checking the installed files…",86);
   int repairs=0;
   var list=File.ReadAllLines(Path.Combine(stage,"integrity.tsv"));
   int finished=0;
   Parallel.ForEach(list,new ParallelOptions{MaxDegreeOfParallelism=5},line=>{
    var parts=line.Split('\t');
    if(Sum(Safe(stage,parts[1])).Replace("-","").ToLowerInvariant()!=parts[0])throw new IOException("Installation verification failed for "+parts[1]);
    if(Directory.Exists(dest)){
     string prev=Safe(dest,parts[1]);
     if(!File.Exists(prev)||Sum(prev).Replace("-","").ToLowerInvariant()!=parts[0])Interlocked.Increment(ref repairs);
    }
    int count=Interlocked.Increment(ref finished);
    if(count%200==0)Report("Checking files… "+count+" of "+list.Length,86+8*count/list.Length);
   });
   File.WriteAllText(Path.Combine(stage,".clipscout"),installId);
   File.WriteAllLines(Path.Combine(stage,"setup.path"),new[]{original,Sum(original)});
   if(qa)File.WriteAllText(Path.Combine(stage,"qa.install"),"qa");
   Report("Creating shortcuts…",95);
   if(Directory.Exists(dest))Directory.Move(dest,old);
   try{
    Directory.Move(stage,dest);
    foreach(string l in links){
     if(File.Exists(l)&&Shortcuts.Target(l)!=app)continue;
     Shortcuts.Create(l,app,label);
    }
    using(var key=Registry.CurrentUser.CreateSubKey(entry)){
     key.SetValue("DisplayName",label);key.SetValue("DisplayVersion","1.0.0-rc.1");
     key.SetValue("DisplayIcon",app);key.SetValue("InstallLocation",dest);
     key.SetValue("UninstallString",Q(Path.Combine(dest,"Uninstall.exe")));
     key.SetValue("NoModify",1);key.SetValue("NoRepair",1);
    }
   }catch{
    if(Directory.Exists(dest))Directory.Move(dest,stage);
    if(Directory.Exists(old))Directory.Move(old,dest);
    throw;
   }
   if(Directory.Exists(old))try{Clean(old);}catch(Exception e){TraceStep(e.Message);}
   Report("Ready",100);TraceStep("Installation verified. Changed or missing files "+repairs);
  }finally{if(File.Exists(zip))File.Delete(zip);}
 }
#endif
}
