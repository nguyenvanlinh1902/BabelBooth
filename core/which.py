"""Đoán một câu là tiếng nào trong hai tiếng, dựa trên chữ mà bộ nghe viết ra.

Parakeet 600M nghe được mọi tiếng châu Âu và tự viết đúng tiếng đang nói, nên nhìn chữ chắc hơn nhiều so với đoán từ âm thanh.
Mỗi tiếng chỉ cần các từ hay gặp nhất và những chữ cái riêng của nó.
"""
import math

WORDS = {
    "en": "the of and to in is that it was for on are as with his they at be this from have or had by not but what all were we when your can said there use an each which she do how their if will up other about out many then them these so some her would make like him into time has look two more go see no way could people my than first been call who its now find long down day did get come made may i you he just know really because going don't it's",
    "fr": "le la les de des du et à un une est en que qui dans pour pas sur se ce il elle au aux par avec ne sont plus son sa ses mais ou nous vous ils elles je tu on été être cette ces comme tout tous fait leur leurs si même aussi bien peut très sans où y donc alors c'est j'ai qu'il d'un d'une l'on ont avoir était quand deux encore ça",
    "de": "der die und in den von zu das mit sich des auf für ist im dem nicht ein eine als auch es an werden aus er hat dass sie nach wird bei einer um am sind noch wie einem über einen so zum war haben nur oder aber vor zur bis mehr durch man sein wurde sei kann ich du wir ihr mir mich wenn was habe schon hier diese dieser gibt ja jetzt sehr",
    "es": "el la de que y a en un ser se no haber por con su para como estar tener le lo todo pero más hacer o poder decir este ir otro ese si me ya ver porque dar cuando él muy sin vez mucho saber qué sobre mi alguno mismo yo también hasta los las del al una es son fue está están hay era nos cómo esto eso todos dos entre desde han ha tiene pueden sus",
    "it": "il di che e la in un a per è una sono mi ho non ti con si lo ma ha le cosa se come da ci no questo qui hai del della dei delle nel nella al alla dal dalla sul i gli più anche o tutto bene so perché quando chi molto era essere stato dove questa quello io lei lui noi loro degli alle ai dell'acqua c'è un'altra poi solo fatto suo sua può hanno due già anni",
    "pt": "o a de que e do da em um para é com não uma os no se na por mais as dos como mas foi ao ele das tem à seu sua ou ser quando muito há nos já está eu também só pelo pela até isso ela entre era depois sem mesmo aos ter seus quem nas me esse eles estão você tinha foram essa num nem suas meu às minha têm numa pelos elas havia seja qual será nós são pode vai isto aqui",
    "nl": "de het een van en in is dat op te zijn met voor niet aan er om ook als dan maar bij nog naar uit wordt was door over ze zich hij worden heeft hebben kan tot die deze dit wel geen meer veel werd ik je we jij wij u mijn zo wat hun haar hem moet zou kunnen al waar omdat toen zij onder tussen tegen na of",
    "pl": "i w z na do się nie to że jest o jak a po co tak za od przez dla być są tym czy ale jego jej ich był była było oraz tylko już może które który która także przy ze ma lub ja ty on ona my wy mnie bardzo kiedy gdzie tego tej ten ta te bo pod nad można jako więc sobie",
    "cs": "a v se na je že s z do o k i to ve pro si za by jako ale od po tak jsou který která které nebo až jsem být bylo byl byla není ze co při už jen podle také může jeho jejich této tento tato aby jsme když kde ještě ne které mezi před bude mají má velmi než",
    "sk": "a v sa na je že s z do o k i to vo pre si za by ako ale od po tak sú ktorý ktorá ktoré alebo až som byť bolo bol bola nie zo čo pri už len podľa tiež môže jeho ich tejto tento táto aby sme keď kde ešte medzi pred bude majú má veľmi než boli ktorí so",
    "sl": "in je v na da se za so ki z s po pa ne o tudi kot od do bi bil bila bilo iz ali pri ni sta lahko še samo ker če kako kaj ko to ta te jih jo ga mu ji sem smo bodo bo med pred zaradi zelo več vse vendar kjer kateri katera nekaj",
    "hr": "i u je na da se za su od s o a ne koji koja koje što to kao iz po ali do bi bio bila bilo sa te ili nije može ako kako samo još već sve prema nakon ima biti sam smo će gdje kada njegov ovaj ova ovo taj ta kod između zbog vrlo više jer tijekom također",
    "ro": "de și în a la cu pe că nu un o să din este ce care pentru mai se sunt au fost sau dar ca prin după când fi are lor sa său lui ei el ea noi voi eu această acest acestea foarte pot poate dacă cum unde fără între până atât numai doar am ai era fiind al ale cel cea unei unui",
    "hu": "a az és hogy nem is egy ez meg de ha csak már van volt mint vagy azt el még ki amely ezt be után kell lehet nagyon mert minden aki ami akkor majd sem lesz lett ő én te mi ti ők között által több során volna így itt ott pedig ezek azok illetve fel le",
    "sv": "och i att det som en på är av för med till den har de inte om ett men var jag sig från vi så kan när år han under också efter eller nu sin där vid mot ska skulle kommer ut får finns vara hade alla andra mycket än här då sedan över bara in blir upp även vad du hon mellan dessa detta",
    "da": "og i at det som en på er af for med til den har de ikke om et men var jeg sig fra vi så kan når år han under også efter eller nu sin der ved mod skal skulle kommer ud får findes være havde alle andre meget end her da siden over kun ind bliver op hvad du hun mellem disse dette blev hvor nogle",
    "fi": "ja on ei että se oli hän mutta ovat kun niin kuin myös tai joka mukaan sen ole jos hänen jotka sekä vain voi ne tämä jo nyt mitä minä sinä me te he olla ollut kanssa jälkeen vielä sitä siitä tämän koska kaikki joita jossa voivat noin olivat siellä joten eivät",
    "et": "ja on ei et see oli ta aga kui nii ka või kes mis selle ole siis tema nende ning ainult võib need juba nüüd mida ma sa me te nad olla olnud koos pärast veel seda sellest selles sest kõik kus saab umbes olid seal välja oma üle mitte väga üks kuid",
    "lv": "un ir ar no uz par ka bija kas to tā bet vai pēc kā ne arī tika var viņš viņa viņi es tu mēs jūs šis šī tas tie lai pie tikai jau vairāk gan līdz savu ļoti kad kur nav būt ko ja pirms starp visi tiek šo bez",
    "lt": "ir yra į iš su kad buvo ne kaip bet tai apie po už ar taip pat jis ji jie aš tu mes jūs šis ši tas nuo prie tik jau daugiau iki savo labai kai kur nėra būti ką jei prieš tarp visi per gali jo jų buvo dėl kuris kuri arba šio",
    "ru": "и в не на что я с он а как это по но она к у из за то же все мы вы от так о был была было были для они до при или если только уже его её их чтобы когда где который которые может быть есть ещё очень этот эта эти нет бы чем также во со",
    "uk": "і в не на що я з він а як це по але вона до у із за то ж всі ми ви від так о був була було були для вони при або якщо тільки вже його її їх щоб коли де який які може бути є ще дуже цей ця ці немає би ніж також та й зі під час",
    "bg": "и в не на че аз с той а как това по но тя към у от за то са всички ние вие така о беше бил била било били те до при или ако само вече го я ги когато където който които може да е още много този тази тези няма би също във със се ще като след през",
    "el": "και το να του η της με που την από για είναι στο τον τα οι στην των σε ότι θα δεν τη ένα μια αυτό ή αλλά στη στα όπως μπορεί έχει ήταν πολύ όταν αυτή αυτά μας σας εγώ εσύ αυτός πριν μετά",
}
WORDS = {code: frozenset(words.split()) for code, words in WORDS.items()}
LETTERS = {
    "en": "", "fr": "àâæçéèêëîïôœùûüÿ", "de": "äöüß", "es": "áéíñóúü¿¡", "it": "àèéìòù", "pt": "áâãàçéêíóôõú", "nl": "ëïéó",
    "pl": "ąćęłńóśźż", "cs": "áčďéěíňóřšťúůýž", "sk": "áäčďéíĺľňóôŕšťúýž", "sl": "čšž", "hr": "čćđšž", "ro": "ăâîșțşţ",
    "hu": "áéíóöőúüű", "sv": "åäöé", "da": "æøåé", "fi": "äöå", "et": "äöüõšž", "lv": "āčēģīķļņšūž", "lt": "ąčęėįšųūž",
    "ru": "ыэёъщйюяжцчшьбвгдзилнп", "uk": "іїєґщйюяжцчшьбвгдзилнп", "bg": "ъщйюяжцчшьбвгдзилнп", "el": "αβγδεζηθικλμνξοπρστυφχψωάέήίόύώς",
}
SURE = 2.0  # hơn nhau chừng này thì khỏi cần hỏi thêm bộ đoán bằng âm thanh


def compare(text, first, second):
    """Dương là giống `first` hơn, âm là giống `second` hơn; càng xa 0 càng chắc."""
    score = 0.0
    for word in text.lower().replace("’", "'").split():
        word = word.strip(".,;:?!…\"'()«»„“”-–")
        score += (word in WORDS[first]) - (word in WORDS[second])
        letters = set(word)
        # Một chữ cái riêng của tiếng này mà tiếng kia không có là dấu hiệu mạnh, nhưng tên riêng cũng có thể mang chữ lạ.
        only_first = letters & (set(LETTERS[first]) - set(LETTERS[second]))
        only_second = letters & (set(LETTERS[second]) - set(LETTERS[first]))
        score += 0.8 * (bool(only_first) - bool(only_second))
    return score


def share(text, first, second, heard):
    """Khả năng là `first`, từ 0 tới 1. `heard()` là khả năng đoán từ âm thanh, chỉ gọi khi chữ chưa đủ rõ."""
    score = compare(text, first, second)
    if abs(score) < SURE:
        chance = min(max(heard(), 0.02), 0.98)
        score += 0.6 * math.log(chance / (1 - chance))
    return 1 / (1 + math.exp(-score))
