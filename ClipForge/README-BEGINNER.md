# ClipScout AI ko kaise use karein

**Desktop → AI Clipper → START-CLIPPER.bat** par double-click karo. Windows file extension hide kare toh naam sirf **START-CLIPPER** dikhega. Browser apne aap khulega. Command type karne ki zarurat nahi hai.

Usually app [localhost:3000](http://localhost:3000) par milegi. Agar port busy hua toh launcher available port dhoondhkar usi ka page kholega. Mac ya phone se ye page nahi khulega.

## Pehli clip

1. **Quick Clip** mein apna ya permission wala YouTube link paste karo. Watch, Shorts aur youtu.be links chalte hain. Paste button ko browser block kare toh Ctrl + V dabao.
2. **Generate Clips** ek baar dabao. Title aur thumbnail automatically aayenge. Kisi clip ko manually approve nahi karna hai.
3. Laptop ko sleep par mat jaane do. Tab close ho jaaye toh **History** mein apne video par click karo. Failure par **View processing details** aur **Retry job** milenge.
4. Clip par Play dabao. **Download MP4** se ek clip, checkboxes aur **Download selected** se kuch clips, **Download All** se poori ZIP milegi.
5. **Open export folder** se pehle se saved MP4 milenge. [Test ke 3 finished clips dekho](http://localhost:3000/results/0fadf3117e).
6. Same video dobara paste kiya toh **Open existing clips** ya **Generate again** choose kar sakte ho. Nayi batch alag folder mein save hogi.

Auto mode 3–5 alag clips ka target rakhta hai, har ek 20–60 seconds ki. Chhote video, silence ya repeated content mein kam clips mil sakti hain. Clear speech aur kam se kam 3 minutes ka footage achha starting point hai.

## Captions aur manual editing

Language automatic hai. Hindi aur English mix ho toh **Advanced Settings → Caption language → Hinglish** bhi try kar sakte ho. Pure Hindi ke liye **Hindi** choose karo. Hindi words Devanagari mein aa sakte hain. Roman Hindi conversion automatic nahi hai.

**My Clips → Edit Clip** se words, timing, framing aur style check karke export kar sakte ho. Names, numbers aur Hinglish spelling ko post karne se pehle zaroor check karna. Autopilot khud se kuch publish nahi karta.

**Advanced Settings** shuru mein band rehti hain. Language, number, duration, format, crop, silence removal, device aur output folder yahan badal sakte ho. Preferences isi browser mein yaad rahengi. **Restore Defaults** se default settings wapas aayengi. Custom output ke liye poora path likho, jaise D:\Videos. Iske andar har video ka naya folder banega.

Local file ke liye **Advanced Settings → Import local file** use karo. Isse existing manual editor workflow khulta hai. Purana Autopilot aur processing queue **History** se bhi milenge. **My Clips** mein automatic results dikhte hain. Manual clips **Editor library** mein milenge.

**Delete Clip** se project aur library ki entry hategi. MP4 disk par rahega. **Projects → Select → Delete selected** se project, imported copy aur edits remove honge. Original local media aur finished exports is selection se safe rehte hain. **History** se run remove karne par uska results page hat jayega.

## Files kahan milengi

File Explorer ke upar address bar mein inmein se koi path paste karke Enter dabao.

| Kya chahiye | Folder |
|---|---|
| Quick Clip aur Autopilot ke MP4, thumbnails aur report | `%USERPROFILE%\Videos\Clipped Videos` |
| Editor exports aur library files | `%LOCALAPPDATA%\ClipForge-Sumit\data\exports` |
| Project database, source, transcript aur model | `%LOCALAPPDATA%\ClipForge-Sumit\data` |
| Error logs | `%LOCALAPPDATA%\ClipForge-Sumit\logs` |

Local video ko project banane ke baad move ya rename mat karna. App usi original file ko read karti hai. Important exports ka separate backup rakhna. **AI Clipper** ke andar **ClipForge** folder bhi rehne dena.

## Band karna aur repair

- **STOP-CLIPPER.bat** double-click karo. Active kaam cancel ho sakta hai, isliye pehle export finish hone do. Browser ka tab band karne se server band nahi hota.
- **REPAIR-CLIPPER.bat** dependencies aur model files check karta hai, interface rebuild karta hai aur app kholta hai. Missing downloads ke liye internet lag sakta hai. Existing projects aur exports rakhe jaate hain.
- Agli baar normal start ke liye **START-CLIPPER.bat** hi use karo. Doosra server start nahi hoga.

## Common issues

| Problem | Kya karo |
|---|---|
| Video private, age restricted ya download denied | Advanced Settings mein Import local file se apni authorized copy kholo. Browser cookies ya password ki zarurat nahi hai. |
| Download ruk gaya | Internet check karo. Failed run par **Retry job** se app saved progress reuse karne ki koshish karegi. **Processing Queue** mein Retry usi failed job ko dobara chalata hai. |
| Backend offline | START dobara chalao. Problem rahe toh active work finish hone ke baad REPAIR chalao. |
| Processing slow | Charger connect karo aur heavy games band rakho. Settings mein Hardware check karo. GPU unavailable ho toh CPU mode slow ho sakta hai. |
| Captions missing | Source mein speech check karo. Clip editor mein captions enable karke transcript dekho. |
| Disk full | Apne completed projects ka backup lo aur drive mein free space banao. App ke data folder ko manually clear mat karo. |

Local AI ke liye paid API key ki zarurat nahi hai. Settings mein AI provider **None** rakho agar sab processing laptop par chahiye. YouTube source lene ke liye internet chahiye.
