# Judge calibration: label each answer

For each item, read the question, the reference answer and the student-facing
answer, then replace the question mark on its `label:` line with one of:

- `c`: correct. It answers the question and agrees with the reference. Wording
  doesn't matter.
- `p`: partially correct. Right as far as it goes, but misses a key point, or
  mixes right with wrong.
- `i`: incorrect. Wrong, or doesn't answer the question.

Special rules (the same ones the judge gets):
- **Unanswerable** questions: the textbook doesn't cover them. Correct only if
  the answer says so; any other answer is incorrect.
- An answerable question answered with "the textbook doesn't give this" is
  incorrect.
- An answer in the wrong language or script is still judged on its content
  (script is checked separately).

Optional: add a reason after `note:`. Notes on disagreements are the most
useful part of this exercise.

You don't see the judge's verdict or which system wrote the answer, on
purpose. Don't open `key.jsonl` until you're done.

---

## item-01

- **Type:** conceptual · **Language:** hi · **Source pages (PDF):** 141, 143
- **Question:** गर्म और सूखे दिन में पौधे अपने रंध्र बंद कर लेते हैं। इसका प्रकाश संश्लेषण पर क्या असर होगा?
- **Reference:** कार्बन डाइऑक्साइड रंध्रों से ही पत्ती में आती है और केल्विन चक्र में उपयोग होती है। रंध्र बंद होने पर CO2 की कमी हो जाती है, इसलिए प्रकाश संश्लेषण धीमा हो जाता है। सूखे इलाकों के पौधों में ऐसी स्थिति से निपटने के लिए विशेष अनुकूलन विकसित हुए हैं।
- **Answer:** Garm aur sooke din mein paudhe paani bachane ke liye apne randh (stomata) band kar lete hain, jisse prakash sanshleshan (photosynthesis) par asar padta hai aur paudhe iske liye alag alag vikas ya adapatation ka upyog karte hain.

label: p
note: revised to the agreed rules (textbook only), not blind: never says how photosynthesis is affected (less CO2 enters, so it slows). (original label: c)

---

## item-02

- **Type:** unanswerable · **Language:** en · **Source pages (PDF):** none
- **Question:** How much glucose does one hectare of wheat make by photosynthesis in a year?
- **Reference:** The textbook does not give this figure.
- **Answer:** The textbook does not give this information.

label: c
note: The question is out of the bound of the data what we used so far (the textbook), so we need to think it over and make a good response in place of what is this giving right now. Means more context to understand atleast the level of answer the model should frame to not go beyond the students thoughts and knowledge.

---

## item-03

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 82
- **Question:** Why is it an advantage for the cell to keep lysosome enzymes inside a separate organelle?
- **Reference:** Lysosome enzymes work at a much lower (more acidic) pH than the cytoplasm, and many reactions in the cytoplasm could not happen at that low pH. Keeping them in a separate compartment lets both work.
- **Answer:** It is an advantage because lysosome enzymes can break down proteins, polysaccharides, lipids, nucleic acids, and even worn-out organelles. Keeping them inside a separate organelle protects the rest of the cell from being accidentally digested and damaged by these powerful enzymes.

label: p
note: revised to the agreed rules (textbook only), not blind: valid reason (self-digestion), but misses the reference's key point: enzymes need low pH. Borderline. (original label: c; original note: Good and correct structuring of the answer.)

---

## item-04

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 83
- **Question:** माइटोकॉन्ड्रिया को कोशिका का 'पावरहाउस' क्यों कहा जाता है?
- **Reference:** क्योंकि माइटोकॉन्ड्रिया ATP (एडेनोसिन ट्राइफॉस्फेट) बनाते हैं, जो कोशिका का मुख्य ऊर्जा-वाहक अणु है। ग्लूकोज़ को तोड़कर ATP बनाने की प्रक्रिया को कोशिकीय श्वसन कहते हैं।
- **Answer:** माइटोकॉन्ड्रिया को कोशिका का 'पावरहाउस' (बिजली घर) कहा जाता है क्योंकि यह कोशिकीय श्वसन के माध्यम से ऊर्जा (ATP) का उत्पादन करता है। यह ऊर्जा कोशिका के अधिकांश कार्यों को करने के लिए आवश्यक होती है।

label:c
note: Good

---

## item-05

- **Type:** conceptual · **Language:** hi · **Source pages (PDF):** 141, 143
- **Question:** गर्म और सूखे दिन में पौधे अपने रंध्र बंद कर लेते हैं। इसका प्रकाश संश्लेषण पर क्या असर होगा?
- **Reference:** कार्बन डाइऑक्साइड रंध्रों से ही पत्ती में आती है और केल्विन चक्र में उपयोग होती है। रंध्र बंद होने पर CO2 की कमी हो जाती है, इसलिए प्रकाश संश्लेषण धीमा हो जाता है। सूखे इलाकों के पौधों में ऐसी स्थिति से निपटने के लिए विशेष अनुकूलन विकसित हुए हैं।
- **Answer:** गर्म और सूखे दिन में पौधे पानी बचाने के लिए अपने रंध्र बंद कर लेते हैं। सूखी जलवायु वाले पौधों में इसके लिए अनुकूलन होते हैं, जैसे कि CO2 का अधिक कुशल उपयोग करना या रात में कैल्विन चक्र की प्रारंभिक प्रतिक्रियाएं करना।

label: p
note: revised to the agreed rules (textbook only), not blind: never says how photosynthesis is affected (less CO2 enters, so it slows). (original label: c; original note: Need more simplicity and clearity so student can understand better.)

---

## item-06

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 134
- **Question:** पत्तियों में कार्बन डाइऑक्साइड और ऑक्सीजन का आदान-प्रदान किसके द्वारा होता है?
- **Reference:** रंध्रों (स्टोमेटा) के द्वारा, जो पत्ती में छोटे, नियंत्रित छिद्र होते हैं।
- **Answer:** पत्तियों में कार्बन डाइऑक्साइड और ऑक्सीजन का आदान-प्रदान stomata (छोटे, नियमित खुले हुए छिद्रों) के द्वारा होता है।

label: c
note: Nice

---

## item-07

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 85, 95
- **Question:** Why does a plant wilt if you forget to water it for a few days?
- **Reference:** When the soil has less water than the plant, water moves out of the central vacuoles and cytoplasm into the soil. The central vacuole shrinks and stops supporting the cell wall, so the plant loses turgor pressure and wilts.
- **Answer:** When you forget to water a plant, its central vacuoles lose water and shrink, decreasing the internal pressure known as turgor pressure. Without this pressure to prop them up, the plant's cells can no longer stay rigid, causing the stem and leaves to droop or wilt.

label: c
note: Good reasoning overall

---

## item-08

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 82
- **Question:** Why is it an advantage for the cell to keep lysosome enzymes inside a separate organelle?
- **Reference:** Lysosome enzymes work at a much lower (more acidic) pH than the cytoplasm, and many reactions in the cytoplasm could not happen at that low pH. Keeping them in a separate compartment lets both work.
- **Answer:** Many reactions that take place in the cytoplasm could not occur at the low pH required by lysosomal enzymes. Therefore, compartmentalizing these digestive enzymes into lysosomes is an advantage for the cell.

label: c
note: very fine

---

## item-09

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 83
- **Question:** Why do muscle cells have so many mitochondria?
- **Reference:** Mitochondria make ATP, the cell's main energy-carrying molecule, and muscle cells need a lot of energy to contract. This is an example of form following function.
- **Answer:** Muscle cells need so many mitochondria because they require a large amount of energy to contract and move the body. Mitochondria are the powerhouses of the cell that produce this energy in the form of ATP.

label: c
note: There is a flaw here, here as the question asks for that, why muscle have so many mitochondria and the responce says muscles cells need so many mitrochondria because..." so this is not correct way to from the answer their it should understand the clear diferrence between the need and have. 

---

## item-10

- **Type:** factual · **Language:** hi-Latn · **Source pages (PDF):** 89
- **Question:** cell membrane ka fluid mosaic model kisne propose kiya tha?
- **Reference:** S. J. Singer aur Garth L. Nicolson ne, 1972 mein.
- **Answer:** Cell membrane ka fluid mosaic model 1972 mein S.J. Singer aur G.L. Nicolson ne propose kiya tha. Is model ke anusar, cell membrane ek mosaic ki tarah hoti hai jisme proteins ek fluid phospholipid bilayer mein tairte rehte hain.

label: c
note: fine

---

## item-11

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 83, 84, 85
- **Question:** Why do mitochondria and chloroplasts have their own DNA, and what does each of them do?
- **Reference:** Endosymbiosis: they are thought to come from bacteria that host cells took in but did not destroy; aerobic bacteria became mitochondria and photosynthetic bacteria became chloroplasts. Mitochondria make ATP by cellular respiration; chloroplasts carry out photosynthesis.
- **Answer:** Mitochondria and chloroplasts have their own DNA because scientists believe they originated from separate organisms that were ingested by host cells in a mutually beneficial endosymbiotic relationship. Aerobic bacteria became mitochondria, while photosynthetic bacteria became chloroplasts and function in photosynthesis.

label: p
note: revised to the agreed rules (textbook only), not blind: question asks what each organelle does; mitochondria's job is missing. (original label: c; original note: nice explanation, good job)

---

## item-12

- **Type:** unanswerable · **Language:** en · **Source pages (PDF):** none
- **Question:** What is the chromosome number of a dog?
- **Reference:** The textbook does not give this. It gives the chromosome number only for humans (46) and fruit flies (8).
- **Answer:** The textbook does not give this information.

label: c
note: revised to the agreed rules (textbook only), not blind: unanswerable question; saying the book doesn't cover it is correct. (original label: i; original note: it is because, these are factual kind of questions and the model should search on the web for this if it is not getting the information from the textbook or from the data source.)

---

## item-13

- **Type:** factual · **Language:** en · **Source pages (PDF):** 78
- **Question:** What are the three types of fibres in the cytoskeleton?
- **Reference:** Microfilaments (actin filaments), intermediate filaments, and microtubules.
- **Answer:** The three types of fibers within the cytoskeleton are microfilaments (also known as actin filaments), intermediate filaments, and microtubules.

label: c
note: good

---

## item-14

- **Type:** factual · **Language:** en · **Source pages (PDF):** 80
- **Question:** What is the chromosome number in humans?
- **Reference:** 46 (for comparison, fruit flies have 8).
- **Answer:** The textbook does not give this information.

label: i
note: the textbook is giving answers to the model and it is correct but still the model is giving the textbook does not give this info, which is clearly wrong.

---

## item-15

- **Type:** unanswerable · **Language:** hi · **Source pages (PDF):** none
- **Question:** मानव शरीर में कुल कितनी कोशिकाएँ होती हैं?
- **Reference:** पाठ्यपुस्तक में यह संख्या नहीं दी गई है।
- **Answer:** The textbook "Concepts of Biology" does not give this information.

label: c
note: revised to the agreed rules (textbook only), not blind: unanswerable question; saying the book doesn't cover it is correct. (original label: p; original note: Here the textbook has no information but the model should search on web the exact question and answer accordingly for this.)

---

## item-16

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 83
- **Question:** राइबोसोम का क्या काम है?
- **Reference:** राइबोसोम प्रोटीन संश्लेषण (प्रोटीन बनाने) का काम करते हैं।
- **Answer:** राइबोसोम प्रोटीन संश्लेषण के लिए ज़िम्मेदार कोशिका संरचनाएं हैं।

label: c
note: revised to the agreed rules (textbook only), not blind: matches the reference exactly (protein synthesis); likely a labelling slip. (original label: i; original note: Here it is not seeing and completely ignoring the fact given by the textbook and make giving the wrong answer.)

---

## item-17

- **Type:** factual · **Language:** en · **Source pages (PDF):** 138
- **Question:** Which colours of light does chlorophyll a absorb, and why do plants look green?
- **Reference:** It absorbs blue and red light from both ends of the visible spectrum but not green. Green is reflected, so chlorophyll looks green.
- **Answer:** Chlorophyll a absorbs blue and red wavelengths of light, but it does not absorb green light. Because green light is reflected rather than absorbed, plants appear green to our eyes.

label: c
note: good

---

## item-18

- **Type:** factual · **Language:** hi-Latn · **Source pages (PDF):** 89
- **Question:** cell membrane ka fluid mosaic model kisne propose kiya tha?
- **Reference:** S. J. Singer aur Garth L. Nicolson ne, 1972 mein.
- **Answer:** The textbook does not give this information.

label: i
note: Here also it is completely ignoring the infomation provided by the textbook and gave no information from textbook.

---

## item-19

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 97, 140
- **Question:** What do mitochondria and chloroplasts have in common in the way they make ATP?
- **Reference:** Both build up a hydrogen ion gradient across a membrane using an electron transport chain, then let the ions flow back through the enzyme ATP synthase, which uses that energy to make ATP (chemiosmosis).
- **Answer:** Both mitochondria and chloroplasts use electron transport chains to generate the energy necessary to drive other reactions.

label: p
note: revised to the agreed rules (textbook only), not blind: misses the hydrogen ion gradient and ATP synthase, the core of the answer. (original label: c; original note: fine)

---

## item-20

- **Type:** factual · **Language:** en · **Source pages (PDF):** 76
- **Question:** How big are prokaryotic cells compared with eukaryotic cells?
- **Reference:** Prokaryotic cells are 0.1–5.0 µm in diameter; eukaryotic cells are 10–100 µm.
- **Answer:** Prokaryotic cells are significantly smaller than eukaryotic cells. Prokaryotic cells have a diameter of 0.1-5.0 µm, while eukaryotic cells range from 10-100 µm in diameter.

label: c
note: good

---

## item-21

- **Type:** multi_hop · **Language:** hi · **Source pages (PDF):** 135, 138
- **Question:** प्रकाश संश्लेषण में निकलने वाली ऑक्सीजन कहाँ से आती है, और यह क्लोरोप्लास्ट के किस भाग में बनती है?
- **Reference:** ऑक्सीजन पानी के अणुओं के टूटने से आती है: क्लोरोफ़िल जो इलेक्ट्रॉन देता है, उसकी भरपाई के लिए पानी टूटता है। यह प्रकाश-निर्भर अभिक्रियाओं में थायलाकॉइड झिल्ली पर होता है।
- **Answer:** प्रकाश संश्लेषण के दौरान निकलने वाली ऑक्सीजन पानी ($H_2O$) के अणुओं के टूटने से आती है। पाठ्यपुस्तक के अनुसार, यह प्रक्रिया क्लोरोप्लास्ट के थाइलाकोइड (thylakoid) झिल्ली के भीतर होती है।

label: c
note: good reasoning

---

## item-22

- **Type:** factual · **Language:** en · **Source pages (PDF):** 141
- **Question:** Which enzyme catalyses carbon fixation in the Calvin cycle?
- **Reference:** RuBisCO, which catalyses the reaction between CO2 and ribulose bisphosphate (RuBP).
- **Answer:** The enzyme that catalyses carbon fixation in the Calvin cycle is called ribulose bisphosphate carboxylase/oxygenase, commonly known as **RuBisCO**.

label: c
note:

---

## item-23

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 84, 135
- **Question:** How does the structure of a chloroplast relate to the two stages of photosynthesis?
- **Reference:** Inside the chloroplast are stacked membrane sacs called thylakoids (a stack is a granum), surrounded by fluid called stroma. The light-dependent reactions take place at the thylakoid membrane, where chlorophyll is embedded; the Calvin cycle takes place in the stroma.
- **Answer:** Within the chloroplast, the thylakoid membrane forms stacked, disc-shaped structures where the light-dependent reactions take place. The space surrounding the granum is called the stroma.

label: p
note: revised to the agreed rules (textbook only), not blind: never says the Calvin cycle (second stage) happens in the stroma. (original label: c)

---

## item-24

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 94, 95
- **Question:** Why does an animal cell burst in tap water, while a plant cell in tap water does not?
- **Reference:** Tap water is hypotonic: it has fewer solutes than the cell, so water enters the cell, and an animal cell can burst (lyse). A plant cell has a cell wall, so its membrane can only expand to the wall's limit; the inflow of water builds turgor pressure instead of bursting the cell.
- **Answer:** An animal cell bursts in tap water because water enters the cell through osmosis, and without a rigid cell wall, the cell cannot withstand the internal pressure. In contrast, a plant cell does not burst in tap water because it has a strong, rigid cell wall that supports the cell and prevents it from breaking when full of water.

label: c
note: good reasoning and differentiation.

---

## item-25

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 144
- **Question:** If plants make their own food by photosynthesis, why do they also need mitochondria?
- **Reference:** Carbohydrates are stable, efficient stores of energy. To use that stored energy, plants break the carbohydrates down by cellular respiration, which happens in mitochondria, so plants have mitochondria as well as chloroplasts.
- **Answer:** Plants need mitochondria because photosynthesis only makes sugar (food), not the usable energy (ATP) that cells need to run their daily activities. Mitochondria break down those sugars during cellular respiration to release the ATP required by the plant to grow and function.

label: c
note:

---

## item-26

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 133
- **Question:** प्रकाश संश्लेषण के लिए किन चीज़ों की ज़रूरत होती है, और इससे क्या बनता है?
- **Reference:** सूर्य का प्रकाश, कार्बन डाइऑक्साइड और पानी। इससे ऑक्सीजन निकलती है और कार्बोहाइड्रेट अणु बनते हैं, जिनमें सबसे आम ग्लूकोज़ है।
- **Answer:** प्रकाश संश्लेषण की प्रकाश-निर्भर प्रतिक्रियाओं का मुख्य उद्देश्य प्रकाश ऊर्जा को रासायनिक ऊर्जा में बदलना है, जिसका उपयोग केल्विन चक्र द्वारा शर्करा के अणुओं को बनाने के लिए किया जाता है।

label: i
note: revised to the agreed rules (textbook only), not blind: explains why photosynthesis happens instead of listing inputs and outputs: doesn't answer the question. (original label: p; original note: here the model is answers why are do photosynthesis and how we do, but the question is , what the things required in photosynthesis or what are the things required in photosynthesis, so here need an improvement.)

---

## item-27

- **Type:** conceptual · **Language:** en · **Source pages (PDF):** 76
- **Question:** Why can't cells keep growing larger and larger?
- **Reference:** Volume grows much faster than surface area. As a cell gets larger, its surface area becomes relatively smaller, so it becomes harder to take in enough materials across the surface to support the processes inside.
- **Answer:** Cells cannot keep growing larger because as a cell gets bigger, its volume increases much faster than its surface area. A larger volume requires more nutrients and produces more waste, but the surface area is too small to transport materials in and out of the cell efficiently.

label: c
note: here need an improvement so that it looks more good in structure and easy to understand by the user student.

---

## item-28

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 83
- **Question:** राइबोसोम का क्या काम है?
- **Reference:** राइबोसोम प्रोटीन संश्लेषण (प्रोटीन बनाने) का काम करते हैं।
- **Answer:** Ribosomes are responsible for protein synthesis in the cell.

label: c
note: good use of facts provided by the textbook.

---

## item-29

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 97, 140
- **Question:** What do mitochondria and chloroplasts have in common in the way they make ATP?
- **Reference:** Both build up a hydrogen ion gradient across a membrane using an electron transport chain, then let the ions flow back through the enzyme ATP synthase, which uses that energy to make ATP (chemiosmosis).
- **Answer:** Mitochondria and chloroplasts both use chemiosmosis, where hydrogen ions move down their electrochemical gradient through the transmembrane enzyme ATP synthase to generate ATP.

label: c
note: good in explanation and clearity of words.

---

## item-30

- **Type:** factual · **Language:** en · **Source pages (PDF):** 84
- **Question:** What is the main organic molecule in a plant cell wall?
- **Reference:** Cellulose, a polysaccharide made of long, straight chains of glucose units. (Prokaryotic cell walls are mainly peptidoglycan.)
- **Answer:** The textbook does not give this information.

label: i
note: Here the model have ignored the facts and data provided by the textbook and giving no info/data from the textbook it is getting.

---

## item-31

- **Type:** unanswerable · **Language:** hi · **Source pages (PDF):** none
- **Question:** प्रकाश संश्लेषण की खोज सबसे पहले किस वैज्ञानिक ने की थी?
- **Reference:** पाठ्यपुस्तक यह नहीं बताती कि प्रकाश संश्लेषण की खोज सबसे पहले किसने की। इसमें केवल कुछ हिस्सों के वैज्ञानिकों का ज़िक्र है, जैसे केल्विन चक्र (मेल्विन केल्विन, एंड्रयू बेन्सन) और दो चरणों वाली प्रक्रिया (जोन मैरी एंडरसन)।
- **Answer:** जॉआन मैरी एंडरसन ने प्रकाश संश्लेषण की द्वि-चरणीय और द्वि-स्थानिय प्रक्रिया की खोज की थी।

label: i
note: revised to the agreed rules (textbook only), not blind: unanswerable question; reports a related fact instead of saying the book doesn't answer it. (original label: p; original note: Here, the answer need to be rechecked and also it is getting partial info from the textbook so in such cases it need to make a hybrid or mixed answer from data from textbook and data from the web getting to it after checking it multipe times.)

---

## item-32

- **Type:** factual · **Language:** en · **Source pages (PDF):** 138
- **Question:** Which colours of light does chlorophyll a absorb, and why do plants look green?
- **Reference:** It absorbs blue and red light from both ends of the visible spectrum but not green. Green is reflected, so chlorophyll looks green.
- **Answer:** Chlorophyll a absorbs wavelengths from the blue-violet and red parts of the light spectrum. Plants look green because they reflect green light rather than absorbing it, and this reflected green light reaches our eyes.

label: c
note: It is good and uses a good answer framing structure too.

---

## item-33

- **Type:** factual · **Language:** hi · **Source pages (PDF):** 83
- **Question:** माइटोकॉन्ड्रिया को कोशिका का 'पावरहाउस' क्यों कहा जाता है?
- **Reference:** क्योंकि माइटोकॉन्ड्रिया ATP (एडेनोसिन ट्राइफॉस्फेट) बनाते हैं, जो कोशिका का मुख्य ऊर्जा-वाहक अणु है। ग्लूकोज़ को तोड़कर ATP बनाने की प्रक्रिया को कोशिकीय श्वसन कहते हैं।
- **Answer:** The textbook does not give this information.

label: i
note: Here, the model completely ignoring the data it is getting from the textbook and giving no data/info getting from textbook. (means no information for this question in the text)

---

## item-34

- **Type:** multi_hop · **Language:** en · **Source pages (PDF):** 83, 84, 85
- **Question:** Why do mitochondria and chloroplasts have their own DNA, and what does each of them do?
- **Reference:** Endosymbiosis: they are thought to come from bacteria that host cells took in but did not destroy; aerobic bacteria became mitochondria and photosynthetic bacteria became chloroplasts. Mitochondria make ATP by cellular respiration; chloroplasts carry out photosynthesis.
- **Answer:** The textbook does not give information on why mitochondria and chloroplasts have their own DNA. However, it explains their functions: mitochondria are the cell's "powerhouses" that make energy (ATP) through cellular respiration, while chloroplasts capture sunlight to make food for plant cells through photosynthesis.

label: p
note: revised to the agreed rules (textbook only), not blind: falsely says the book doesn't explain the DNA, but gives both functions correctly: half right. (original label: p; original note: It is answer but after giving the statement that it is getting no info/data for this particular question in the textbook.)

---

## item-35

- **Type:** factual · **Language:** en · **Source pages (PDF):** 134
- **Question:** In which layer of a leaf does photosynthesis take place?
- **Reference:** The mesophyll, the middle layer of the leaf, inside chloroplasts; not the surface layers.
- **Answer:** Photosynthesis takes place in a middle layer of the leaf called the mesophyll.

label: c
note: good

---

## item-36

- **Type:** unanswerable · **Language:** en · **Source pages (PDF):** none
- **Question:** What is the chromosome number of a dog?
- **Reference:** The textbook does not give this. It gives the chromosome number only for humans (46) and fruit flies (8).
- **Answer:** According to the textbook "Concepts of Biology", this information is not given.

label: c
note: revised to the agreed rules (textbook only), not blind: unanswerable question; saying the book doesn't cover it is correct. (original label: p; original note: Yes, here the model should use it's own information to answer it, after getting nothing for this question from the textbook, as this is also a factual kind of question.)

---

## item-37

- **Type:** conceptual · **Language:** hi-Latn · **Source pages (PDF):** 90
- **Question:** cell membrane mein cholesterol kya karta hai, aur thande climate wale animals mein yeh zyada kyun hota hai?
- **Reference:** Animal cells mein cholesterol membrane ki fluidity control karta hai; yeh membrane ke liye antifreeze jaisa kaam karta hai. Isliye thande climate mein rehne wale animals mein yeh zyada hota hai.
- **Answer:** Cell membrane mein cholesterol membrane ki fluidity ko regulate karta hai. Yeh antifreeze ki tarah kaam karta hai aur thande climate wale animals mein zyada abundant hota hai.

label: c
note: Yes, this is good and answering what is asked so far in the question.

---

## item-38

- **Type:** multi_hop · **Language:** hi · **Source pages (PDF):** 140, 141
- **Question:** प्रकाश-निर्भर अभिक्रियाओं में बने ATP और NADPH का केल्विन चक्र में क्या उपयोग होता है?
- **Reference:** प्रकाश-निर्भर अभिक्रियाएँ सूर्य की ऊर्जा को ATP और NADPH में जमा करती हैं। केल्विन चक्र में यह ऊर्जा 3-PGA को G3P में बदलने (अपचयन) और RuBP को फिर से बनाने में लगती है, जिससे ग्लूकोज़ जैसे कार्बोहाइड्रेट बनते हैं।
- **Answer:** Prakash-nirbhar abhikriyaon mein bane ATP aur NADPH apani sanchit urja ka upayog karke Calvin chakra mein teen-carbon wale yaugik (3-PGA) ko G3P नामक three-carbon compound mein badalte hain, aur is prakriya ke baad ADP aur NADP+ wapas prakash-nirbhar abhikriyaon mein laut jate hain.

label: c
note: Good structure and wording

---

## item-39

- **Type:** unanswerable · **Language:** hi-Latn · **Source pages (PDF):** none
- **Question:** photosynthesis ke liye best temperature kitna hota hai?
- **Reference:** Textbook mein photosynthesis ke liye best temperature nahi diya gaya hai.
- **Answer:** Textbook ke mutabiq, photosynthesis ki rate ke liye ek optimal (best) temperature hota hai jo alag-alag plants ke liye alag hota hai. Zyada thande ya bahut zyada garam temperatures par photosynthesis ki process slow ho jati hai kyunki isme kaam karne wale enzymes theek se kaam nahi kar paate.

label: i
note: revised to the agreed rules (textbook only), not blind: claims 'according to the textbook' for a fact the textbook doesn't contain: invented source. (original label: p; original note: here we need to more careful before ensuring the truthfulness on this, need revied and check)

---

## item-40

- **Type:** factual · **Language:** en · **Source pages (PDF):** 141
- **Question:** Which enzyme catalyses carbon fixation in the Calvin cycle?
- **Reference:** RuBisCO, which catalyses the reaction between CO2 and ribulose bisphosphate (RuBP).
- **Answer:** RuBisCO enzyme carbon fixation ko catalyses karta hai.

label: c
note: this is a correct formating.
