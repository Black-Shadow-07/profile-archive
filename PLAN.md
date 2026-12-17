# Profile Archive V2 - প্ল্যান / Plan

## বাংলা
এটি Profile Archive V2-এর ধাপে ধাপে কাজের প্ল্যান। নতুন ফাইল দিয়ে শুরু হবে, পুরনো কোড থেকে কিছু নেওয়া হবে না।

### সিদ্ধান্ত
- সব পেজ login-এর পেছনে থাকবে, Archive সহ।
- প্রথমবার চালু হলে admin ID ও পাসওয়ার্ড ব্যবহারকারী নিজে সেট করবেন। পাসওয়ার্ড কোথাও লেখা থাকবে না।
- ৫ বার ভুল login-এ ১০ মিনিট সীমা থাকবে।
- Session timeout (নির্দিষ্ট সময় কাজ না করলে নিজে থেকে logout) এখন বাদ, পরের সংস্করণে যোগ হবে।
- ডিজাইন: গাঢ় কালো প্রিমিয়াম থিম। উপরের ডান কোণে Log in লিংক।
- Dashboard: মোট profile ও page, screenshot ও link-এর হিসাব, সাম্প্রতিক তালিকা।

### ধাপ
1. অরিজিনাল দেখা (শুধু পড়া): বৈশিষ্ট্যের তালিকা নেওয়া।
2. কাঠামো তৈরি: নতুন ফোল্ডার ও খালি ফাইল।
3. কনফিগ: ডেটাবেসের পথ, ছবির ফোল্ডার, HOST ও PORT।
4. ডেটাবেস: Profiles, Screenshots, PostLinks, Users টেবিল।
5. প্রথম সেটআপ: admin ID ও পাসওয়ার্ড ব্যবহারকারী নিজে সেট করবেন।
6. Login ব্যবস্থা: সব পেজ login-এর পেছনে, ২০ বার ভুলে ১ মিনিট সীমা, Log out।
7. Dashboard: পরিসংখ্যান, সাম্প্রতিক তালিকা, গাঢ় কালো ডিজাইন।
8. Profile যোগ ও সম্পাদনা: Type, নাম, লিংক, ছবি, cover, বিবরণ, mobile ও email (ঐচ্ছিক), একাধিক screenshot, একাধিক post link।
9. তালিকা (List): filter, search, sort, পৃষ্ঠা নম্বর।
10. Profile পাতা: cover, ছবি, তথ্য, post link, screenshot গ্যালারি।
11. User ব্যবস্থাপনা (শুধু admin): user তৈরি, password reset, মোছা।
12. PDF রিপোর্ট: বাংলা লেখা ঠিকভাবে।
13. পরীক্ষা: প্রতিটি ধাপ চালিয়ে যাচাই।
14. হস্তান্তর: ব্যাকআপ নিয়ম ও নতুন README।

### সিদ্ধান্ত (আপডেট)
- শুধু একটি অ্যাডমিন প্যানেল থাকবে, login সহ। login ছাড়া import পেজ নেই।
- পুরনো profile ডেটা স্থানান্তর হবে না। নতুন ডেটা ব্যবহারকারী নিজে ঢোকাবেন।
- পুরনো ব্যবস্থার ফিল্ড কাঠামো (Type, নাম, লিংক, ছবি, বিবরণ, mobile, email, screenshot, post link) নতুন ডেটাবেসে বজায় থাকবে।

## English
Step-by-step plan for Profile Archive V2. New files only; no code is carried over from the original folder.

### Decisions
- All pages sit behind login, including Archive.
- On first start, the admin sets the admin ID and password. No password is stored in files.
- Five failed logins block for 10 minutes.
- Session timeout is deferred to a later version.
- Design: premium dark theme, Log in link at the top right.
- Dashboard: totals, screenshot and link counts, recent entries.

### Steps
1. Read the original (read only).
2. Create the structure.
3. Configuration (paths, host, port). No password.
4. Database tables: Profiles, Screenshots, PostLinks, Users.
5. First-run setup: the admin sets ID and password.
6. Login: all pages protected, lockout after 20 failures for 1 minute, logout.
7. Dashboard.
8. Add and edit profiles or pages.
9. List with filter, search, sort, pages.
10. Profile page.
11. User management (admin only).
12. PDF report with Bangla text.
13. Testing each step.
14. Handover and new README.

### Decisions (updated)
- One admin panel only, with login. No separate public import page.
- Old profile data is not moved. New data is entered by the user.
- The old field structure (Type, name, link, pictures, details, mobile, email, screenshots, post links) is kept in the new database.
