$ErrorActionPreference = "Stop"

$CP = "tools\lib\*"
$DATA = "data\cve_sample_2019_2023.arff"
$OUT_DIR = "results"
New-Item -ItemType Directory -Force -Path $OUT_DIR | Out-Null

$STWV = "weka.filters.unsupervised.attribute.StringToWordVector -R first-last -W 2000 -prune-rate -1.0 -C -T -I -N 0 -L -stemmer weka.core.stemmers.NullStemmer -stopwords-handler weka.core.stopwords.Null -M 2"

Write-Host "1) Inspecting Top-25 Information Gain terms..."
java -Xmx2g -cp $CP weka.filters.unsupervised.attribute.StringToWordVector `
  -i $DATA -o "$OUT_DIR\tfidf_temp.arff" -c last `
  -R first-last -W 2000 -prune-rate -1.0 -C -T -I -N 0 -L `
  -stemmer weka.core.stemmers.NullStemmer -stopwords-handler weka.core.stopwords.Null -M 2

java -Xmx2g -cp $CP weka.attributeSelection.InfoGainAttributeEval `
  -i "$OUT_DIR\tfidf_temp.arff" -c 1 `
  -s "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 25" `
  | Out-File -FilePath "$OUT_DIR\infogain_top25.txt" -Encoding utf8

Remove-Item "$OUT_DIR\tfidf_temp.arff" -Force

Write-Host "2) Running ZeroR baseline..."
java -Xmx2g -cp $CP weka.classifiers.rules.ZeroR `
  -t $DATA -c last -x 10 -s 1 -o `
  | Out-File -FilePath "$OUT_DIR\zeror.txt" -Encoding utf8

$classifiers = @(
  @{ Name = "nbm";  Class = "weka.classifiers.bayes.NaiveBayesMultinomial"; Opts = "" },
  @{ Name = "smo";  Class = "weka.classifiers.functions.SMO"; Opts = "" },
  @{ Name = "rf";   Class = "weka.classifiers.trees.RandomForest"; Opts = "-I 100 -num-slots 4" }
)

foreach ($clf in $classifiers) {
  $cname = $clf.Name
  $cclass = $clf.Class
  $copts = $clf.Opts
  $fullClf = if ($copts) { "$cclass $copts" } else { $cclass }

  Write-Host "3) Running All Features (TF-IDF W=2000) with $cname..."
  java -Xmx2g -cp $CP weka.classifiers.meta.FilteredClassifier `
    -t $DATA -c last -x 10 -s 1 -o `
    -F "$STWV" `
    -W $cclass -- $copts.Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries) `
    | Out-File -FilePath "$OUT_DIR\${cname}_all.txt" -Encoding utf8

  foreach ($k in @(200, 500, 1000)) {
    Write-Host "4) Running Top-$k InfoGain Features with $cname..."
    $attrSel = "weka.filters.supervised.attribute.AttributeSelection -E \`"weka.attributeSelection.InfoGainAttributeEval\`" -S \`"weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N $k\`""
    $multi = "weka.filters.MultiFilter -F \`"$STWV\`" -F \`"$attrSel\`""

    java -Xmx2g -cp $CP weka.classifiers.meta.FilteredClassifier `
      -t $DATA -c last -x 10 -s 1 -o `
      -F $multi `
      -W $cclass -- $copts.Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries) `
      | Out-File -FilePath "$OUT_DIR\${cname}_ig${k}.txt" -Encoding utf8
  }
}

Write-Host "All Task 3 WEKA experiments completed!"
