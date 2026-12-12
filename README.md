# INC Kolhapur reels bot

Roz subah 7:00 AM IST par ye chalta hai: taaza Maharashtra news dhoondhta hai (Claude + web search), har claim ka source check karta hai, Marathi reels (1080x1920, 10 sec, original music) banata hai, aur 10 slots mein schedule karta hai.

## Setup (ek baar, 20 minute)

1. GitHub par free account banao, ek **public** repo banao (naam: inc-reels-bot) aur is folder ki saari files upload karo. Repo public isliye chahiye ki reels ka link Instagram/Metricool ko khula milna chahiye. Isme koi secret nahi hai, keys neeche Secrets mein jati hain.
2. Repo mein Settings > Secrets and variables > Actions > **Secrets** mein ye daalo:
   - `ANTHROPIC_API_KEY`: console.anthropic.com se API key
   - `METRICOOL_TOKEN`: Metricool Account Settings > API (is ke liye Metricool ka plan API support karna chahiye)
3. Same jagah **Variables** mein: `PUBLISHER` = `metricool`, aur `DRY_RUN` = `true`
4. Actions tab > "plan reels daily" > Run workflow (dry_run = true). 10 se 15 minute baad "reels" artifact download karo aur reels aur captions (data/queue.json) dekho.
5. Sab theek lage to `DRY_RUN` ko `false` kar do. Agle din se roz apne aap chalega.

## Instagram direct mode (Metricool ke bina)
`PUBLISHER=instagram`, secret `IG_ACCESS_TOKEN` (Meta developer app se, permissions: instagram_content_publish, pages_show_list, instagram_basic). `IG_USER_ID` already config mein hai. Isme publish.yml har 30 minute chalke slot aane par reel post karta hai.

## Control
- `src/config.py`: REELS_PER_DAY, SLOTS (time), MODEL.
- `src/news.py`: SYSTEM prompt mein content rules (source zaroori, aarop ki bhasha, victim ki pehchaan nahi). Ye rules badalne ho to yahin.
- Agar fact check 10 se kam posts pass kare to utne hi post hote hain, kuch pad nahi karta.

## Jo test nahi hua (pehle din dhyan se dekho)
Renderer, music, queue aur scheduling ka logic test ho chuka hai. Ye teen cheezein asli accounts ke bina test nahi ho sakti thi: Claude API ka news step, GitHub Releases ka link Metricool/Instagram accept karta hai ya nahi, aur Metricool API ka exact format. Pehle dry run karo, phir DRY_RUN=false karke sirf ek din dekho.
